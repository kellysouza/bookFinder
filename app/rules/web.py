"""One page a web search returned, and the part of its text the model reads."""

import math
import os
from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import urlsplit

PAGES_WITH_TEXT = 3
MAX_PAGE_TEXT_CHARS = 4000
MIN_TEXT_LINE_CHARS = 40
HEAD_CHARS = 2000
"""With PAGE_READ=chunks, the model still reads the first 2,000 characters, as it does today."""
CHUNK_CHARS = 800
CHUNK_OVERLAP_CHARS = 150
MAX_CHUNKS_PER_PAGE = 40
"""40 chunks of 800 characters reach about 28,000 characters into a page's prose."""
CHUNK_GAP = " … "


@dataclass(frozen=True)
class SearchHit:
    """One page the search returned. page_text is the page's own text, when the search sent it."""

    title: str
    url: str
    snippet: str
    page_text: str = ""


def page_excerpt(text: str) -> str:
    """Return the page's prose for the model: lines of at least 40 characters, up to 4,000 characters.

    Short lines are menus, buttons, and sign-up prompts. A forum or question page puts the
    member-like question first and the answers that name the book after it, so the excerpt
    keeps going past the snippet.
    """
    return page_prose(text)[:MAX_PAGE_TEXT_CHARS]


def page_prose(text: str) -> str:
    """Return the page's lines of at least 40 characters, joined into one line."""
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return " ".join(line for line in lines if len(line) >= MIN_TEXT_LINE_CHARS)


def page_reading_mode() -> str:
    """Return how the model reads a page's text: "first" or "chunks".

    `PAGE_READ=chunks` keeps the first 2,000 characters, splits the rest of the page into chunks,
    and fills the other 2,000 with the chunks closest in meaning to the member's clue. Anything
    else, or no value, keeps the first 4,000 characters.
    """
    return "chunks" if os.environ.get("PAGE_READ", "").strip().lower() == "chunks" else "first"


def page_head(text: str) -> str:
    """Return the first 2,000 characters of the page's prose, ending at a space."""
    prose = page_prose(text)
    if len(prose) <= HEAD_CHARS:
        return prose
    space = prose.rfind(" ", 0, HEAD_CHARS + 1)
    return prose[: space if space > 0 else HEAD_CHARS]


def page_chunks(text: str) -> list[str]:
    """Split the prose after the head into chunks of about 800 characters that overlap by about 150.

    A page whose prose fits in 4,000 characters has no chunks: the model reads all of it.
    A chunk ends at a space, so no word is cut. At most 40 chunks are kept.
    """
    prose = page_prose(text)
    if len(prose) <= MAX_PAGE_TEXT_CHARS:
        return []
    rest = prose[len(page_head(text)) :].strip()
    chunks: list[str] = []
    start = 0
    while start < len(rest) and len(chunks) < MAX_CHUNKS_PER_PAGE:
        end = min(start + CHUNK_CHARS, len(rest))
        if end < len(rest):
            space = rest.rfind(" ", start + CHUNK_OVERLAP_CHARS + 1, end)
            end = space if space > 0 else end
        chunks.append(rest[start:end].strip())
        if end == len(rest):
            break
        next_start = rest.find(" ", end - CHUNK_OVERLAP_CHARS, end)
        start = next_start + 1 if next_start > start else end
    return [chunk for chunk in chunks if chunk]


def cosine(left: Sequence[float], right: Sequence[float]) -> float:
    """Return the cosine similarity of two vectors, or 0 when either is all zeros."""
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    norm = math.sqrt(sum(a * a for a in left)) * math.sqrt(sum(b * b for b in right))
    return dot / norm if norm else 0.0


def picked_chunks(
    head: str, chunks: Sequence[str], vectors: Sequence[Sequence[float]], clue: Sequence[float]
) -> list[int]:
    """Return the indexes of the chunks closest to the clue that fit after the head, in page order."""
    ranked = sorted(range(len(chunks)), key=lambda index: -cosine(vectors[index], clue))
    picked: list[int] = []
    used = len(head)
    for index in ranked:
        cost = len(CHUNK_GAP) + len(chunks[index])
        if used + cost <= MAX_PAGE_TEXT_CHARS:
            picked.append(index)
            used += cost
    return sorted(picked)


def head_and_chunks(head: str, chunks: Sequence[str], picked: Sequence[int]) -> str:
    """Return the head, then the picked chunks in page order, at most 4,000 characters."""
    return CHUNK_GAP.join([head, *(chunks[index] for index in picked)])[:MAX_PAGE_TEXT_CHARS]


def _site(address: str) -> str:
    """Return the host of an address, or the text itself when it is only a site name."""
    text = address.strip().casefold()
    host = urlsplit(text).hostname if "://" in text else text.split("/")[0]
    return (host or "").removeprefix("www.")


def _page_words(page: SearchHit) -> str:
    """Return the page's title, snippet, and text as one lowercase line."""
    return " ".join(f"{page.title} {page.snippet} {page.page_text}".casefold().split())


def names_book(page: SearchHit, title: str, author: str) -> bool:
    """Return whether the page names this book: the author's full name, or the title with the author's surname.

    A title alone is not enough, because a short title such as "The Fall" appears on unrelated pages.
    """
    text = _page_words(page)
    full_name = " ".join(author.casefold().split())
    if full_name and full_name in text:
        return True
    surname = full_name.split()[-1] if full_name else ""
    wanted = " ".join(title.casefold().split())
    return bool(surname) and bool(wanted) and surname in text and wanted in text


def page_for(title: str, author: str, found_via: str | None, pages: list[SearchHit]) -> str | None:
    """Return the returned page to link for this book, or None.

    Only a page that names the book can be linked. Among those, the page the model gave comes
    first: the same address, then the same site. Otherwise the first page that names the book.
    """
    naming = [page.url for page in pages if names_book(page, title, author)]
    if not naming:
        return None
    if found_via is None:
        return naming[0]
    wanted = found_via.strip()
    if wanted in naming:
        return wanted
    site = _site(wanted)
    return next((url for url in naming if _site(url) == site), naming[0])
