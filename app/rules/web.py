"""Which named books a web search result may support."""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class SearchHit:
    """One page the search returned."""

    title: str
    url: str
    snippet: str


def _flat(text: str) -> str:
    return " ".join(text.lower().split())


def title_in_hits(title: str, hits: Sequence[SearchHit]) -> bool:
    """Return whether this title appears in a hit title or snippet."""
    needle = _flat(title)
    if not needle:
        return False
    return any(needle in _flat(f"{hit.title} {hit.snippet}") for hit in hits)
