"""One page a web search returned, and the part of its text the model reads."""

from dataclasses import dataclass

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
