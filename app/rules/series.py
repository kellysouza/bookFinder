"""When the finder may say where a book falls in a series."""

import re
from collections.abc import Sequence

from app.rules.web import SearchHit

_ORDINALS = r"first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|last|final|next|\d+(?:st|nd|rd|th)"
_NUMBERS = r"one|two|three|four|five|six|seven|eight|nine|ten|\d+"
_ORDER = re.compile(
    rf"\b(?:{_ORDINALS})\s+(?:book|novel|volume|installment|instalment|entry)\b"
    rf"|\b(?:book|volume)\s+#?\s*(?:{_NUMBERS})\b"
    r"|\b(?:starts|opens|begins|kicks off)\s+the\s+(?:series|saga|trilogy)\b"
    r"|\b(?:series|saga|trilogy)\s+(?:starts|opens|begins)\s+with\b"
    r"|\b(?:sequel|prequel)\b",
    re.IGNORECASE,
)


def states_series_order(text: str) -> bool:
    """Return whether the text says where a book falls in a series, as in "the second book" or "book 1"."""
    return bool(_ORDER.search(text))


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part.strip()]


def _page_text(page: SearchHit) -> str:
    return f"{page.title} {page.snippet} {page.page_text}"


def series_order_backed(pages: Sequence[SearchHit]) -> bool:
    """Return whether a page from this turn states a series order the finder can repeat.

    The model's memory of a series is not a source: it once called another author's book the
    first of a series. Only a page the web search returned on this turn counts.
    """
    return any(states_series_order(_page_text(page)) for page in pages)


def unbacked_series_order(texts: Sequence[str], pages: Sequence[SearchHit]) -> bool:
    """Return whether any of the texts states a series order that no page from this turn backs."""
    if series_order_backed(pages):
        return False
    return any(states_series_order(text) for text in texts)


def without_series_order(text: str) -> str:
    """Return the text without its sentences that say where a book falls in a series."""
    return " ".join(sentence for sentence in _sentences(text) if not states_series_order(sentence))
