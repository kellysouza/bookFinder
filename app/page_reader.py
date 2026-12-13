"""Read the parts of a page closest to the member's clue, used when `PAGE_READ=chunks`."""

import time
from collections.abc import Callable, Sequence

import logfire

from app.embeddings import Embedder, GatewayEmbedder
from app.rules.web import (
    cosine,
    head_and_chunks,
    page_chunks,
    page_excerpt,
    page_head,
    page_reading_mode,
    picked_chunks,
)

ReadPages = Callable[[str, list[str]], list[str]]
LOGGED_CHUNK_CHARS = 120


class ChunkReader:
    """Keeps each page's first 2,000 characters and adds the chunks after it closest to the clue."""

    def __init__(self, embedder: Embedder) -> None:
        self.embedder = embedder

    def read(self, clue: str, texts: list[str]) -> list[str]:
        """Return one excerpt per page text, in the same order.

        The clue and every chunk go in one embedding call. When it fails, each page falls back to
        its first 4,000 characters. A page short enough to read whole is not chunked.
        """
        chunked = [page_chunks(text) for text in texts]
        flat = [chunk for chunks in chunked for chunk in chunks]
        if not flat or not clue.strip():
            return [page_excerpt(text) for text in texts]
        started = time.perf_counter()
        try:
            vectors = self.embedder.embed([clue, *flat])
        except (OSError, ValueError, KeyError) as error:
            logfire.warn("Page chunks not embedded, first characters read instead: {error}", error=str(error))
            return [page_excerpt(text) for text in texts]
        logfire.info(
            "Page chunks embedded: {count} chunks, {chars} characters, {seconds:.2f} s",
            count=len(flat),
            chars=sum(len(chunk) for chunk in flat),
            seconds=time.perf_counter() - started,
        )
        clue_vector = vectors[0]
        excerpts: list[str] = []
        start = 1
        for page, (text, chunks) in enumerate(zip(texts, chunked, strict=True)):
            if not chunks:
                excerpts.append(page_excerpt(text))
                continue
            page_vectors = vectors[start : start + len(chunks)]
            start += len(chunks)
            head = page_head(text)
            picked = picked_chunks(head, chunks, page_vectors, clue_vector)
            _log_picked(page, chunks, page_vectors, clue_vector, picked)
            excerpts.append(head_and_chunks(head, chunks, picked))
        return excerpts


def _log_picked(
    page: int,
    chunks: list[str],
    vectors: Sequence[Sequence[float]],
    clue: Sequence[float],
    picked: list[int],
) -> None:
    """Record which chunks of a page were read, with each one's score and opening words."""
    logfire.info(
        "Page {page}: read chunks {picked} of {count}",
        page=page + 1,
        picked=[index + 1 for index in picked],
        count=len(chunks),
        chunks=[
            f"{index + 1} ({cosine(vectors[index], clue):.3f}): {chunks[index][:LOGGED_CHUNK_CHARS]}"
            for index in picked
        ],
    )


def page_reader() -> ReadPages | None:
    """Return the chunk reader when `PAGE_READ=chunks`, else None (the first 4,000 characters)."""
    if page_reading_mode() != "chunks":
        return None
    return ChunkReader(GatewayEmbedder()).read
