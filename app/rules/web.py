"""One page a web search returned."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SearchHit:
    """One page the search returned."""

    title: str
    url: str
    snippet: str
