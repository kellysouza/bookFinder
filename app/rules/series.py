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
_NAMES_SERIES = re.compile(
    r"\b(?:series|sagas?|trilog(?:y|ies)|duolog(?:y|ies)|tetralog(?:y|ies)|quartets?|sequels?|prequels?)\b",
    re.IGNORECASE,
)


def _sentence_states_order(sentence: str) -> bool:
    return bool(_ORDER.search(sentence)) and bool(_NAMES_SERIES.search(sentence))


def states_series_order(text: str) -> bool:
    """Return whether the text says where a book falls in a series, as in "the second book in the series".

    Only a sentence that names a series counts, so "her first novel" or "a great next book for
    your club" is not a series order.
    """
    return any(_sentence_states_order(sentence) for sentence in _sentences(text))


def _sentences(text: str) -> list[str]:
    """Split at sentence ends, but not after an initial such as the "J." in "Kevin J. Anderson"."""
    return [part.strip() for part in re.split(r"(?<=[.!?])(?<!\b[A-Z]\.)\s+", text.strip()) if part.strip()]


def _page_text(page: SearchHit) -> str:
    return f"{page.title} {page.snippet} {page.page_text}"


def series_order_backed(pages: Sequence[SearchHit]) -> bool:
    """Return whether a page from this turn states a series order the finder can repeat.

    The model's memory of a series is not a source: it once called another author's book the
    first of a series. Only a page the web search returned on this turn counts. A page needs no
    series word in the same sentence, because an order list such as "Book 1: Hidden Empire" often
    names the series only in its title.
    """
    return any(_ORDER.search(_page_text(page)) for page in pages)


def unbacked_series_order(texts: Sequence[str], pages: Sequence[SearchHit]) -> bool:
    """Return whether any of the texts states a series order that no page from this turn backs."""
    if series_order_backed(pages):
        return False
    return any(states_series_order(text) for text in texts)


def without_series_order(text: str) -> str:
    """Return the text without its sentences that say where a book falls in a series."""
    return " ".join(sentence for sentence in _sentences(text) if not states_series_order(sentence))
