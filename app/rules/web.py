"""One page a web search returned, and the part of its text the model reads."""

from dataclasses import dataclass, replace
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


def as_read(page: SearchHit, with_text: bool) -> SearchHit:
    """Return the page as the model read it: its title, its snippet, and, for a top page, its excerpt.

    A Found via link is checked against this, so a page is linked only when the part the model
    read names the book. Text past the excerpt, such as a collapsed comment or a list of other
    posts, is not what led the model to the book.
    """
    return replace(page, page_text=page_excerpt(page.page_text) if with_text else "")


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
