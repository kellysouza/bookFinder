"""Read book records from the Open Library search API."""

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

from app.rules.catalog import CatalogHit, CatalogRecord

SEARCH_URL = "https://openlibrary.org/search.json"
MAX_FIELD_HITS = 10
WORK_URL = "https://openlibrary.org"


class CatalogUnavailable(Exception):
    """Open Library could not be searched. `outcome` is stored on the search row."""

    def __init__(self, outcome: str) -> None:
        super().__init__(outcome)
        self.outcome = outcome


def parse_description(payload: dict[str, Any]) -> str | None:
    """Return the work description, whether Open Library sent a string or an object."""
    description = payload.get("description")
    if isinstance(description, str):
        return description
    if isinstance(description, dict):
        value = description.get("value")
        if isinstance(value, str):
            return value
    return None


def record_from_doc(doc: dict[str, Any], description: str | None) -> CatalogRecord | None:
    """Return a catalog record from one search document, or None when it has no title or author."""
    title = doc.get("title")
    authors = doc.get("author_name") or []
    if not isinstance(title, str) or not title.strip() or not authors:
        return None
    author = authors[0]
    if not isinstance(author, str) or not author.strip():
        return None
    year = doc.get("first_publish_year")
    pages = doc.get("number_of_pages_median")
    isbns = doc.get("isbn") or []
    isbn = isbns[0] if isbns and isinstance(isbns[0], str) else None
    return CatalogRecord(
        title=title.strip(),
        author=author.strip(),
        year=year if isinstance(year, int) else None,
        page_count=pages if isinstance(pages, int) else None,
        isbn=isbn,
        description=description,
    )


def _subjects(doc: dict[str, Any]) -> tuple[str, ...]:
    """Return the string subjects on this search document."""
    raw = doc.get("subject") or []
    if not isinstance(raw, list):
        return ()
    return tuple(item for item in raw if isinstance(item, str))


def hit_from_doc(doc: object) -> CatalogHit | None:
    """Return a search hit, or None when the document has no title or author."""
    if not isinstance(doc, dict):
        return None
    record = record_from_doc(doc, None)
    if record is None:
        return None
    key = doc.get("key")
    return CatalogHit(
        record.title,
        record.author,
        record.year,
        _subjects(doc),
        record.page_count,
        record.isbn,
        key if isinstance(key, str) else None,
    )


def _field_params(title: str | None, author: str | None, subject: str | None) -> dict[str, str]:
    """Return the Open Library fields that were actually given."""
    params: dict[str, str] = {}
    for name, value in (("title", title), ("author", author), ("subject", subject)):
        if value is not None and value.strip():
            params[name] = value.strip()
    return params


def fetch_json(url: str) -> dict[str, Any]:
    """GET one Open Library URL and return its JSON object."""
    request = urllib.request.Request(url, headers={"User-Agent": "bookfinder/ics603"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode())
    except urllib.error.HTTPError as error:
        if error.code == 429:
            raise CatalogUnavailable("rate-limiting") from error
        raise CatalogUnavailable("down") from error
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        raise CatalogUnavailable("down") from error
    if not isinstance(payload, dict):
        raise CatalogUnavailable("down")
    return payload


class OpenLibraryCatalog:
    """Searches Open Library by title, author, and subject, and fetches a work description."""

    def __init__(self, fetch: Callable[[str], dict[str, Any]] | None = None) -> None:
        self._fetch = fetch or fetch_json

    def search_fields(
        self,
        *,
        title: str | None = None,
        author: str | None = None,
        subject: str | None = None,
    ) -> list[CatalogHit]:
        """Return up to ten hits for the fields the model sent.

        A blank call is not sent. Titles are not filtered for closeness.
        """
        params = _field_params(title, author, subject)
        if not params:
            return []
        params["limit"] = str(MAX_FIELD_HITS)
        url = SEARCH_URL + "?" + urllib.parse.urlencode(params)
        docs = self._fetch(url).get("docs") or []
        if not isinstance(docs, list):
            return []
        hits: list[CatalogHit] = []
        for doc in docs:
            if len(hits) == MAX_FIELD_HITS:
                break
            hit = hit_from_doc(doc)
            if hit is not None:
                hits.append(hit)
        return hits

    def describe(self, hit: CatalogHit) -> CatalogRecord:
        """Return the record for this hit. A failed work page leaves the description empty."""
        try:
            description = self._work_description(hit.work_key)
        except CatalogUnavailable:
            description = None
        return CatalogRecord(
            hit.title,
            hit.author,
            hit.year,
            hit.page_count,
            hit.isbn,
            description,
            hit.work_key,
        )

    def _work_description(self, key: object) -> str | None:
        if not isinstance(key, str) or not key.startswith("/works/"):
            return None
        payload = self._fetch(WORK_URL + key + ".json")
        return parse_description(payload)
