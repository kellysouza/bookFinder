import json
import urllib.error
from typing import Self

import pytest

from app.websearch import (
    MAX_HITS,
    SEARCH_URL,
    SearchHit,
    SearchUnavailable,
    TavilySearch,
    hits_from_payload,
    post_search,
    search_body,
)

FIXTURE = {
    "query": "space romance novels",
    "results": [
        {
            "url": "https://www.goodreads.com/shelf/show/space-romance",
            "title": "Space Romance Books",
            "content": "Polaris Rising by Jessie Mihalik",
        },
        {
            "url": "https://fannaforbooks.com/science-fiction-space-romance-books",
            "title": "10 Sci-Fi Romance Books To Check Out",
            "content": "Winter's Orbit by Everina Maxwell",
        },
        {"title": "Missing a URL"},
        "not a row",
    ],
}


def test_a_tavily_payload_becomes_hits_and_skips_a_broken_row():
    assert hits_from_payload(FIXTURE) == [
        SearchHit(
            "Space Romance Books",
            "https://www.goodreads.com/shelf/show/space-romance",
            "Polaris Rising by Jessie Mihalik",
        ),
        SearchHit(
            "10 Sci-Fi Romance Books To Check Out",
            "https://fannaforbooks.com/science-fiction-space-romance-books",
            "Winter's Orbit by Everina Maxwell",
        ),
    ]


def test_hits_stop_at_eight():
    payload = {
        "results": [
            {"title": f"List {n}", "url": f"https://example.com/{n}", "content": "a book"}
            for n in range(MAX_HITS + 1)
        ]
    }
    assert len(hits_from_payload(payload)) == MAX_HITS
    assert hits_from_payload(payload)[-1].title == "List 7"


def test_an_empty_payload_has_no_hits():
    assert hits_from_payload({}) == []


def test_the_search_body_is_one_basic_search_and_leaves_out_the_key():
    assert search_body("space romance novels") == {
        "query": "space romance novels",
        "search_depth": "basic",
        "max_results": MAX_HITS,
        "include_raw_content": "text",
    }


class _Response:
    def __init__(self, payload: dict[str, object]) -> None:
        self._raw = json.dumps(payload).encode()

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> bool:
        return False


def test_post_search_sends_the_query_and_uses_the_passed_in_urlopen():
    seen: list[urllib.request.Request] = []
    timeouts: list[int] = []

    def urlopen(request: urllib.request.Request, timeout: int) -> _Response:
        seen.append(request)
        timeouts.append(timeout)
        return _Response(FIXTURE)

    payload = post_search("space romance novels", "test-key", urlopen)
    assert payload["query"] == "space romance novels"
    request = seen[0]
    assert request.full_url == SEARCH_URL
    assert request.get_header("Authorization") == "Bearer test-key"
    body = json.loads(request.data.decode())
    assert body["query"] == "space romance novels"
    assert body["search_depth"] == "basic"
    assert request.data is not None
    assert "test-key" not in request.data.decode()
    assert timeouts == [20]


def test_a_missing_key_is_down_and_does_not_call_the_search():
    def post(query: str) -> dict[str, object]:
        raise AssertionError(query)

    search = TavilySearch(post, key="")
    with pytest.raises(SearchUnavailable) as error:
        search.search("space romance novels")
    assert error.value.outcome == "down"


def test_a_failed_call_is_down():
    def urlopen(request: urllib.request.Request, timeout: int) -> _Response:
        assert timeout == 20
        raise urllib.error.URLError(request.full_url)

    with pytest.raises(SearchUnavailable) as error:
        post_search("space romance novels", "test-key", urlopen)
    assert error.value.outcome == "down"


def test_the_finder_search_uses_the_passed_in_post():
    def post(query: str) -> dict[str, object]:
        assert query == "space romance novels"
        return FIXTURE

    hits = TavilySearch(post, key="test-key").search("space romance novels")
    assert [hit.title for hit in hits] == [
        "Space Romance Books",
        "10 Sci-Fi Romance Books To Check Out",
    ]


def test_a_page_text_is_kept_with_its_hit():
    payload = {"results": [{
        "title": "Tiered magic", "url": "https://scifi.stackexchange.com/q/1",
        "content": "The question.", "raw_content": "The question.\nAn answer names The Seventh Tower.",
    }]}
    assert hits_from_payload(payload)[0].page_text == "The question.\nAn answer names The Seventh Tower."
