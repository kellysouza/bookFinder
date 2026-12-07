import urllib.parse

from app.openlibrary import (
    OpenLibraryCatalog,
    matching_doc,
    parse_description,
    record_from_doc,
)
from app.rules.catalog import CatalogRecord


def test_a_string_description_and_an_object_description_both_parse():
    assert parse_description({"description": "A ship sinks."}) == "A ship sinks."
    assert parse_description({"description": {"value": "A ship sinks."}}) == "A ship sinks."
    assert parse_description({}) is None


def test_a_search_document_becomes_a_record():
    record = record_from_doc(
        {
            "title": "Dead Wake",
            "author_name": ["Erik Larson"],
            "first_publish_year": 2015,
            "number_of_pages_median": 430,
            "isbn": ["9780804194617"],
        },
        "The last crossing.",
    )
    assert record == CatalogRecord(
        "Dead Wake", "Erik Larson", 2015, 430, "9780804194617", "The last crossing."
    )


def _title_param(url: str) -> str:
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    return query.get("title", [""])[0]


def test_lookup_confirms_the_novel_when_the_titled_search_returns_a_sneak_peek():
    """The web search named The Terraformers. Open Library files that novel as Terraformers."""

    def fetch(url: str) -> dict[str, object]:
        title = _title_param(url)
        if title == "The Terraformers":
            return {
                "docs": [
                    {
                        "title": "Sneak Peek for the Terraformers",
                        "author_name": ["Annalee Newitz"],
                        "key": "/works/OL1W",
                    }
                ]
            }
        if title == "Terraformers":
            return {
                "docs": [
                    {
                        "title": "Terraformers",
                        "author_name": ["Annalee Newitz"],
                        "key": "/works/OL2W",
                    }
                ]
            }
        return {"description": "People build a city on a moon."}

    record = OpenLibraryCatalog(fetch).lookup("The Terraformers", "Annalee Newitz")
    assert record is not None
    assert record.title == "Terraformers"
    assert record.author == "Annalee Newitz"


def test_search_titles_keeps_close_titles_and_skips_a_different_book():
    """A title search keeps Terraformers and leaves out the sneak peek and the software book."""

    def fetch(url: str) -> dict[str, object]:
        if _title_param(url) or "q=" in url:
            return {
                "docs": [
                    {"title": "Terraformers", "author_name": ["Annalee Newitz"], "key": "/works/OL2W"},
                    {"title": "Terraform : Up & Running", "author_name": ["Yevgeniy Brikman"], "key": "/works/OL3W"},
                    {"title": "Sneak Peek for the Terraformers", "author_name": ["Annalee Newitz"], "key": "/works/OL1W"},
                    {"title": "Terraformers", "author_name": ["George Willson"], "key": "/works/OL4W"},
                    {"title": "The Terraformers", "author_name": ["Stone Waters MD"], "key": "/works/OL5W"},
                ]
            }
        return {"description": "People build a city on a moon."}

    records = OpenLibraryCatalog(fetch).search_titles("terraformer")
    assert [(record.title, record.author) for record in records] == [
        ("Terraformers", "Annalee Newitz"),
        ("Terraformers", "George Willson"),
        ("The Terraformers", "Stone Waters MD"),
    ]
    assert records[0].description == "People build a city on a moon."


def test_search_titles_uses_a_title_word_inside_a_sentence():
    """A sentence that contains a title word searches that word, not the whole line."""
    searched: list[str] = []

    def fetch(url: str) -> dict[str, object]:
        searched.append(url)
        if "q=" in url:
            return {
                "docs": [
                    {"title": "Terraformers", "author_name": ["Annalee Newitz"], "key": "/works/OL2W"},
                    {"title": "Terraform : Up & Running", "author_name": ["Yevgeniy Brikman"], "key": "/works/OL3W"},
                    {"title": "Sneak Peek for the Terraformers", "author_name": ["Annalee Newitz"], "key": "/works/OL1W"},
                    {"title": "Terraformers", "author_name": ["George Willson"], "key": "/works/OL4W"},
                    {"title": "The Terraformers", "author_name": ["Stone Waters MD"], "key": "/works/OL5W"},
                ]
            }
        return {"description": "People build a city on a moon."}

    records = OpenLibraryCatalog(fetch).search_titles("the name has terraform in it")
    assert any("q=terraform" in url for url in searched)
    assert all("name+has" not in url for url in searched)
    assert [(record.title, record.author) for record in records] == [
        ("Terraformers", "Annalee Newitz"),
        ("Terraform : Up & Running", "Yevgeniy Brikman"),
        ("Terraformers", "George Willson"),
    ]


def test_search_titles_logs_each_query_it_sends(monkeypatch):
    logged: list[dict[str, object]] = []

    def info(_message: str, **fields: object) -> None:
        logged.append(fields)

    monkeypatch.setattr("app.openlibrary.logfire.info", info)

    def fetch(url: str) -> dict[str, object]:
        if "q=" not in url:
            return {"description": "Essays."}
        return {
            "docs": [
                {"title": "Body horror", "author_name": ["Anne Elizabeth Moore"], "key": "/works/OL1W"},
                {"title": "Body Horror", "author_name": ["John Taylor"], "key": "/works/OL2W"},
                {"title": "Body horror", "author_name": ["Taylor, John"], "key": "/works/OL3W"},
            ]
        }

    OpenLibraryCatalog(fetch).search_titles("it has diamond in the name, and is body horror")
    assert [(row["query"], row["kept"]) for row in logged] == [
        ("diamond", 0),
        ("name,", 0),
        ("body horror", 3),
    ]


def test_search_titles_skips_the_catalog_when_the_line_has_no_title_word():
    def fetch(url: str) -> dict[str, object]:
        raise AssertionError(url)

    assert OpenLibraryCatalog(fetch).search_titles("it is so") == []


def test_lookup_does_not_keep_a_different_book_that_only_contains_the_title():
    def fetch(url: str) -> dict[str, object]:
        if _title_param(url):
            return {
                "docs": [
                    {
                        "title": "Sneak Peek for the Terraformers",
                        "author_name": ["Annalee Newitz"],
                        "key": "/works/OL1W",
                    }
                ]
            }
        return {"description": "A preview."}

    assert OpenLibraryCatalog(fetch).lookup("Terraformers", "Annalee Newitz") is None


def test_matching_doc_skips_a_different_book():
    docs = [
        {"title": "The Bear and the Nightingale", "author_name": ["Katherine Arden"]},
        {"title": "Blood Music", "author_name": ["Greg Bear"]},
    ]
    found = matching_doc(docs, "Blood Music", "Greg Bear")
    assert found is not None
    assert found["title"] == "Blood Music"
