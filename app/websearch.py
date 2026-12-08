"""Search the web for candidate books. Tavily is the production search."""

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from app.rules.web import SearchHit

SEARCH_URL = "https://api.tavily.com/search"
MAX_HITS = 8

UrlOpen = Callable[..., Any]


class SearchUnavailable(Exception):
    """The web search could not be run. `outcome` is stored on the search row."""

    def __init__(self, outcome: str) -> None:
        super().__init__(outcome)
        self.outcome = outcome


def hits_from_payload(payload: dict[str, Any]) -> list[SearchHit]:
    """Return hits from a Tavily search payload, skipping rows with no title or URL."""
    results = payload.get("results")
    if not isinstance(results, list):
        return []
    hits: list[SearchHit] = []
    for row in results:
        hit = _hit(row)
        if hit is not None:
            hits.append(hit)
        if len(hits) == MAX_HITS:
            break
    return hits


def _hit(row: object) -> SearchHit | None:
    if not isinstance(row, dict):
        return None
    title = row.get("title")
    url = row.get("url")
    if not isinstance(title, str) or not title.strip():
        return None
    if not isinstance(url, str) or not url.strip():
        return None
    content = row.get("content")
    snippet = content if isinstance(content, str) else ""
    raw = row.get("raw_content")
    page_text = raw if isinstance(raw, str) else ""
    return SearchHit(title.strip(), url.strip(), snippet, page_text)


def search_body(query: str) -> dict[str, Any]:
    """Return the JSON body for one basic search with each page's plain text. The key is not in the body."""
    return {"query": query, "search_depth": "basic", "max_results": MAX_HITS, "include_raw_content": "text"}


def post_search(query: str, key: str, urlopen: UrlOpen = urllib.request.urlopen) -> dict[str, Any]:
    """POST one basic search and return the JSON object."""
    if not key.strip():
        raise SearchUnavailable("down")
    request = urllib.request.Request(
        SEARCH_URL,
        data=json.dumps(search_body(query)).encode(),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode())
    except urllib.error.HTTPError as error:
        raise SearchUnavailable("down") from error
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        raise SearchUnavailable("down") from error
    if not isinstance(payload, dict):
        raise SearchUnavailable("down")
    return payload


class TavilySearch:
    """The web search the finder calls. Tests pass their own `post`."""

    def __init__(self, post: Callable[[str], dict[str, Any]] | None = None, *, key: str | None = None) -> None:
        self._key = os.environ.get("TAVILY_API_KEY", "") if key is None else key
        self._post = post or (lambda query: post_search(query, self._key))

    def search(self, query: str) -> list[SearchHit]:
        """Return up to eight hits, or raise SearchUnavailable when the call cannot run."""
        if not self._key.strip():
            raise SearchUnavailable("down")
        try:
            payload = self._post(query)
        except SearchUnavailable:
            raise
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            raise SearchUnavailable("down") from error
        if not isinstance(payload, dict):
            raise SearchUnavailable("down")
        return hits_from_payload(payload)
