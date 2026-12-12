"""Read the parts of a page closest to the member's clue, used when `PAGE_READ=chunks`."""

import time
from collections.abc import Callable

import logfire

from app.embeddings import Embedder, GatewayEmbedder
from app.rules.web import closest_chunks, page_chunks, page_excerpt, page_reading_mode

ReadPages = Callable[[str, list[str]], list[str]]


class ChunkReader:
    """Embeds each page's chunks with the clue in one call and keeps the closest chunks."""

    def __init__(self, embedder: Embedder) -> None:
        self.embedder = embedder

    def read(self, clue: str, texts: list[str]) -> list[str]:
        """Return one excerpt per page text, in the same order.

        When the embedding call fails, each page falls back to its first 4,000 characters.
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
        clue_vector, chunk_vectors = vectors[0], vectors[1:]
        excerpts: list[str] = []
        start = 0
        for chunks in chunked:
            end = start + len(chunks)
            excerpts.append(closest_chunks(chunks, chunk_vectors[start:end], clue_vector))
            start = end
        return excerpts


def page_reader() -> ReadPages | None:
    """Return the chunk reader when `PAGE_READ=chunks`, else None (the first 4,000 characters)."""
    if page_reading_mode() != "chunks":
        return None
    return ChunkReader(GatewayEmbedder()).read
