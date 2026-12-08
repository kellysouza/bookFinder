"""One page a web search returned, and the part of its text the model reads."""

from dataclasses import dataclass
from urllib.parse import urlsplit

PAGES_WITH_TEXT = 3
MAX_PAGE_TEXT_CHARS = 4000
MIN_TEXT_LINE_CHARS = 40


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
    lines = [" ".join(line.split()) for line in text.splitlines()]
    prose = " ".join(line for line in lines if len(line) >= MIN_TEXT_LINE_CHARS)
    return prose[:MAX_PAGE_TEXT_CHARS]


def _site(address: str) -> str:
    """Return the host of an address, or the text itself when it is only a site name."""
    text = address.strip().casefold()
    host = urlsplit(text).hostname if "://" in text else text.split("/")[0]
    return (host or "").removeprefix("www.")


def returned_page(found_via: str, pages: list[str]) -> str | None:
    """Return the returned page the model meant: the same address, or the first page on the same site."""
    wanted = found_via.strip()
    if wanted in pages:
        return wanted
    site = _site(wanted)
    if not site:
        return None
    return next((page for page in pages if _site(page) == site), None)


MIN_NAMED_TITLE_CHARS = 4


def page_naming(title: str, pages: list[SearchHit]) -> str | None:
    """Return the address of the first page whose title, snippet, or text names this book title."""
    wanted = " ".join(title.casefold().split())
    if len(wanted) < MIN_NAMED_TITLE_CHARS:
        return None
    for page in pages:
        text = " ".join(f"{page.title} {page.snippet} {page.page_text}".casefold().split())
        if wanted in text:
            return page.url
    return None
