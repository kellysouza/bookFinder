import urllib.parse

from app.openlibrary import (
    CatalogUnavailable,
    OpenLibraryCatalog,
    matching_doc,
    parse_description,
    record_from_doc,
)
from app.rules.catalog import CatalogHit, CatalogRecord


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


def test_search_fields_sends_only_the_fields_it_was_given_and_keeps_both_subjects():
    seen = []

    def fetch(url: str) -> dict:
        seen.append(url)
        return {"docs": [
            {"title": "The Terraformers", "author_name": ["Annalee Newitz"], "subject": ["Science fiction"], "key": "/works/OL1W"},
            {"title": "Terraform", "author_name": ["Someone"], "subject": ["Nonfiction"], "key": "/works/OL2W"},
        ]}

    hits = OpenLibraryCatalog(fetch).search_fields(title="terraform")
    assert "title=terraform" in seen[0]
    assert "author=" not in seen[0]
    assert "subject=" not in seen[0]
    assert "limit=10" in seen[0]
    assert [hit.subjects for hit in hits] == [("Science fiction",), ("Nonfiction",)]


def test_describe_keeps_the_book_when_the_work_page_is_down():
    def fetch(url: str) -> dict:
        raise CatalogUnavailable("down")

    hit = CatalogHit("Dead Wake", "Erik Larson", 2015, (), 430, "9780804194617", "/works/OL1W")
    record = OpenLibraryCatalog(fetch).describe(hit)
    assert record.title == "Dead Wake"
    assert record.author == "Erik Larson"
    assert record.description is None


def test_search_fields_does_not_call_open_library_when_every_field_is_blank():
    def fetch(url: str) -> dict:
        raise AssertionError(url)

    assert OpenLibraryCatalog(fetch).search_fields(title="  ") == []


def test_matching_doc_skips_a_different_book():
    docs = [
        {"title": "The Bear and the Nightingale", "author_name": ["Katherine Arden"]},
        {"title": "Blood Music", "author_name": ["Greg Bear"]},
    ]
    found = matching_doc(docs, "Blood Music", "Greg Bear")
    assert found is not None
    assert found["title"] == "Blood Music"
