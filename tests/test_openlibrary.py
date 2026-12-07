from app.openlibrary import (
    CatalogUnavailable,
    OpenLibraryCatalog,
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
