import asyncio
import html
import json
import time
from collections.abc import Callable, Iterator

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from opentelemetry import trace
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import Model, override_allow_model_requests
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

from app import telemetry
from app.library import MemoryLibrary
from app.main import (
    Settings,
    app,
    get_catalog,
    get_connection,
    get_model,
    get_new_summarizer,
    get_readback_writer,
    get_search,
    get_store,
    get_summarizer,
)
from app.openlibrary import CatalogUnavailable
from app.rules.catalog import (
    ASK_FOR_MORE,
    SUGGEST_ASK_FOR_MORE,
    CatalogHit,
    CatalogRecord,
)
from app.rules.nomination import CLOSED_MEETING
from app.rules.spoilers import NO_SPOILERS
from app.rules.voice import MAX_SPOKEN_CHARS
from app.websearch import SearchHit, SearchUnavailable

client = TestClient(app)

USABLE = (
    "The Lusitania's last crossing, told from the ship and from the U-boat that followed it."
)


class ConfirmingCatalog:
    """Confirms every title, or only the records it was given."""

    def __init__(self, records: dict[tuple[str, str], CatalogRecord] | None = None) -> None:
        self.records = records

    def search_fields(
        self, *, title: str | None = None, author: str | None = None, subject: str | None = None
    ) -> list[CatalogHit]:
        if not any(value and value.strip() for value in (title, author, subject)):
            return []
        if self.records is not None:
            return [
                CatalogHit(record.title, record.author, record.year, (), record.page_count, record.isbn, None)
                for record in self.records.values()
            ]
        return [
            CatalogHit(
                (title or "Untitled").strip(),
                (author or "Unknown").strip(),
                2015,
                (),
                448,
                "9780804194617",
                "/works/OL27448W",
            )
        ]

    def describe(self, hit: CatalogHit) -> CatalogRecord:
        if self.records is not None:
            for record in self.records.values():
                if record.title.casefold() == hit.title.casefold() and record.author.casefold() == hit.author.casefold():
                    return record
        return CatalogRecord(hit.title, hit.author, hit.year, hit.page_count, hit.isbn, USABLE, hit.work_key)


def answers(output: dict[str, object], *, web: str | None = None, catalog: bool = True) -> FunctionModel:
    """Call the tools once with real fields, then return this final answer.

    TestModel leaves optional tool arguments blank, so it never searches.
    """

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        for message in messages:
            if any(getattr(part, "part_kind", "") == "tool-return" for part in message.parts):
                return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, output)])
        calls: list[ToolCallPart] = []
        if catalog:
            books = output.get("books")
            listed = books if isinstance(books, list) and books else [{"title": "none", "author": "none"}]
            for book in listed:
                if isinstance(book, dict):
                    calls.append(ToolCallPart(
                        "search_open_library",
                        {"title": book.get("title"), "author": book.get("author")},
                    ))
        if web is not None:
            calls.append(ToolCallPart("search_web", {"query": web}))
        return ModelResponse(parts=calls)

    return FunctionModel(respond)


async def stub_summary(
    title: str, author: str, member_text: str, description: str | None, model: Model
) -> tuple[str, str]:
    """Return a fixed summary so the route test does not call the summary model."""
    return "The Lusitania sinks on its last crossing.", "open_library"


class EmptySearch:
    """A search that returns no pages and records the phrase."""

    def __init__(self) -> None:
        self.queries: list[str] = []

    def search(self, query: str) -> list[SearchHit]:
        self.queries.append(query)
        return []


class Pages:
    """A search that returns the given snippets and records the phrase."""

    def __init__(self, *snippets: str) -> None:
        self.queries: list[str] = []
        self._hits = [
            SearchHit("Page", f"https://example.com/{index}", snippet)
            for index, snippet in enumerate(snippets, start=1)
        ]

    def search(self, query: str) -> list[SearchHit]:
        self.queries.append(query)
        return self._hits


@pytest.fixture(autouse=True)
def no_real_model() -> Iterator[None]:
    app.dependency_overrides[get_search] = lambda: EmptySearch()
    with override_allow_model_requests(False):
        yield
    app.dependency_overrides.pop(get_search, None)


@pytest.fixture
def library() -> Iterator[MemoryLibrary]:
    store = MemoryLibrary()
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_catalog] = lambda: ConfirmingCatalog()
    app.dependency_overrides[get_summarizer] = lambda: stub_summary
    yield store
    app.dependency_overrides.pop(get_store, None)
    app.dependency_overrides.pop(get_catalog, None)
    app.dependency_overrides.pop(get_summarizer, None)


@pytest.fixture
def use_model(library: MemoryLibrary) -> Iterator[Callable[[Model], None]]:
    def use(model: Model) -> None:
        app.dependency_overrides[get_model] = lambda: model

    use(TestModel())
    yield use
    app.dependency_overrides.pop(get_model, None)


def test_page_loads():
    assert client.get("/").status_code == 200
    assert client.get("/docs").status_code == 200


def test_a_blank_openapi_url_hides_the_docs(monkeypatch):
    monkeypatch.setenv("OPENAPI_URL", "")
    hidden = FastAPI(openapi_url=Settings().openapi_url or None)
    docs = TestClient(hidden)
    assert docs.get("/docs").status_code == 404
    assert docs.get("/redoc").status_code == 404
    assert docs.get("/openapi.json").status_code == 404


class _AnsweringConnection:
    def execute(self, _query: str) -> "_AnsweringConnection":
        return self

    def fetchone(self) -> tuple[int]:
        return (1,)


def test_postgres_health_reports_an_answer():
    def fake_connection() -> Iterator[object]:
        yield _AnsweringConnection()

    app.dependency_overrides[get_connection] = fake_connection
    try:
        response = client.get("/health/postgres")
    finally:
        app.dependency_overrides.pop(get_connection, None)
    assert response.status_code == 200
    assert response.json() == {"ok": True}


@pytest.mark.parametrize("copy", [
    "Welcome, seeker. Have you a book in mind, or shall I conjure some suggestions?",
    "I have one in mind", "Conjure some for me",
    "Splendid. Tell me all you recall of it, and I shall seek it out.",
    "Splendid. Tell me what manner of books you love, and I shall conjure some.",
    "Alas, the cauldron has gone cold. Please try again.",
    "Our scroll grows long, seeker. Tap New search to begin anew.",
    "Might I suggest these wondrous selections", "Might I suggest this wondrous selection", "New search", "Shelf", "Add to shelf",
    "Hmm... something is coming into focus...", "Speak, and I shall stir the cauldron.",
    "Behold! The cauldron has spoken.",
])
def test_page_contains_the_fixed_copy(copy):
    assert copy in html.unescape(client.get("/").text)


def test_page_shows_the_source_line_on_each_card():
    page = client.get("/").text
    assert "function makeSource(book)" in page
    assert 'source.className = "cardsource"' in page
    assert "book.open_library_url" in page
    assert 'link.rel = "noopener noreferrer"' in page
    assert "card.append(makeSource(book), use)" in page


def test_a_turn_with_no_new_books_keeps_the_cards_on_the_page():
    page = client.get("/").text
    assert "if (answer.books.length > 0) {\n            showBooks(answer.books);" in page


def test_a_card_with_no_work_key_has_no_open_library_link(use_model):
    app.dependency_overrides[get_search] = lambda: Pages("Blood Music by Greg Bear")
    blood = CatalogRecord("Blood Music", "Greg Bear", 1985, 262, None, USABLE)
    app.dependency_overrides[get_catalog] = lambda: ConfirmingCatalog({("blood music", "greg bear"): blood})
    use_model(answers({
        "reply": "That's Blood Music.",
        "books": [{"title": "Blood Music", "author": "Greg Bear", "year": 1985, "reason": "r"}],
    }))
    turns = [{"speaker": "member", "text": "bear, nanotech cells"}]
    response = client.post("/inquire", json={"path": "find", "turns": turns, "books": []})
    assert response.status_code == 200
    assert [book["open_library_url"] for book in response.json()["books"]] == [None]


def test_page_has_the_nomination_form():
    page = client.get("/").text
    assert 'id="nomination-title"' in page
    assert 'id="nomination-author"' in page
    assert 'id="nomination-summary"' in page
    assert 'id="nomination-error"' in page
    assert 'id="nomination-pages"' not in page
    assert 'id="save"' in page
    assert "Adding" in page
    assert "Hmm, let me ponder your words..." in page
    source_line = page[page.index("function makeSource(book)"):page.index("function selectBook(book)")]
    assert "Open Library" not in page.replace(source_line, "")
    assert 'href="/saved"' in page
    assert page.index('id="thread"') < page.index('id="bar"')
    assert page.index('id="bar"') < page.index('id="likely"')
    assert page.index('id="likely"') < page.index('id="form-section"')
    assert 'form.scrollIntoView({ behavior: "smooth", block: "start" })' in page
    assert 'id="saved-list"' not in page
    assert 'id="nomination-search-query"' not in page
    assert client.get("/favicon.ico").status_code == 204
    assert "Search by meaning" not in page


def test_every_page_shows_the_book_icon_in_the_tab():
    icon = client.get("/favicon.svg")
    assert icon.status_code == 200
    assert icon.headers["content-type"].startswith("image/svg+xml")
    assert icon.text.startswith("<svg")
    for path in ("/", "/saved"):
        assert '<link rel="icon" type="image/svg+xml" href="/favicon.svg" />' in client.get(path).text


def test_the_nominations_list_is_its_own_screen():
    page = client.get("/saved").text
    assert client.get("/saved").status_code == 200
    assert "<h1>Shelf</h1>" in page
    assert "Search the shelf" in page
    assert "Search by meaning" not in page
    assert 'id="saved-list"' in page
    assert 'id="nomination-search-query"' in page
    assert "Searching" in page
    assert "Loading the shelf" in page
    assert "pages" in page
    assert "Your message" not in page


def test_the_shelf_search_can_be_cleared_to_see_every_book():
    page = client.get("/saved").text
    assert 'id="nomination-see-all"' in page
    assert "Clear and see all" in page


def test_the_nominations_list_asks_before_deleting():
    page = client.get("/saved").text
    assert "Delete this book from the shelf?" in page
    assert "Yes, delete" in page
    assert "Cancel" in page
    assert 'method: "DELETE"' in page


def test_deleting_a_nomination_removes_it_from_the_list_and_from_search(library):
    for title, description in (
        ("Dead Wake", "The club should read how that ship went down."),
        ("Blood Music", "Cells that think for themselves remake a scientist."),
    ):
        client.post("/nominations", json={
            "title": title,
            "author": "Erik Larson" if title == "Dead Wake" else "Greg Bear",
            "member_description": description,
        })
    listed = client.get("/nominations").json()
    dead_wake = next(book for book in listed if book["title"] == "Dead Wake")
    deleted = client.delete(f"/nominations/{dead_wake['id']}")
    assert deleted.status_code == 200
    assert [book["title"] for book in client.get("/nominations").json()] == ["Blood Music"]
    found = client.post("/nominations/search", json={"query": "The club should read how that ship went down."})
    assert "Dead Wake" not in [book["title"] for book in found.json()]
    assert not any(
        hit.source == "member_saved"
        for hit in library.search("The club should read how that ship went down.")
    )
    assert any(
        hit.source == "member_saved"
        for hit in library.search("Cells that think for themselves remake a scientist.")
    )


def test_deleting_a_nomination_that_is_not_stored_is_a_404(library):
    response = client.delete("/nominations/99")
    assert response.status_code == 404
    assert response.json()["detail"] == "That book is not on the shelf."


def test_terraform_keeps_both_when_the_model_keeps_both(use_model):
    fiction = CatalogHit(
        "The Terraformers", "Annalee Newitz", 2023, ("Science fiction",), 338, None, "/works/OL1W"
    )
    plain = CatalogHit("Terraform", "Someone", 2010, ("Nonfiction",), 200, None, "/works/OL2W")

    class Both(ConfirmingCatalog):
        def search_fields(self, *, title=None, author=None, subject=None):
            return [fiction, plain]

    app.dependency_overrides[get_catalog] = lambda: Both()
    use_model(answers({
        "reply": "Both of these came back.",
        "books": [
            {"title": "The Terraformers", "author": "Annalee Newitz", "year": 2023, "reason": "A novel."},
            {"title": "Terraform", "author": "Someone", "year": 2010, "reason": "The other one."},
        ],
    }))
    body = client.post("/inquire", json={
        "path": "find",
        "turns": [{"speaker": "member", "text": "terraform"}],
    }).json()
    assert [book["title"] for book in body["books"]] == ["The Terraformers", "Terraform"]
    assert body["reply"] == "Both of these came back."


def test_a_failed_description_still_returns_the_card(use_model):
    class DownDetails(ConfirmingCatalog):
        def describe(self, hit: CatalogHit) -> CatalogRecord:
            raise CatalogUnavailable("down")

    app.dependency_overrides[get_catalog] = lambda: DownDetails()
    use_model(answers({
        "reply": "That's Dead Wake.",
        "books": [{"title": "Dead Wake", "author": "Erik Larson", "year": 2015, "reason": "A ship sinks."}],
    }))
    response = client.post("/inquire", json={
        "path": "find",
        "turns": [{"speaker": "member", "text": "a ship sinks"}],
    })
    assert response.status_code == 200
    book = response.json()["books"][0]
    assert book["title"] == "Dead Wake"
    assert book["open_library_description"] is None


def test_the_reply_names_only_the_card_open_library_returned(use_model):
    class OnlyDeadWake(ConfirmingCatalog):
        def search_fields(self, *, title=None, author=None, subject=None):
            if title and "dead wake" in title.casefold():
                return [CatalogHit("Dead Wake", "Erik Larson", 2015, (), 430, None, "/works/OL1W")]
            return []

    app.dependency_overrides[get_catalog] = lambda: OnlyDeadWake()
    use_model(answers({
        "reply": "Here are Dead Wake and The Perfect Storm.",
        "books": [
            {"title": "Dead Wake", "author": "Erik Larson", "year": 2015, "reason": "A ship sinks."},
            {"title": "The Perfect Storm", "author": "Sebastian Junger", "year": 1997, "reason": "Another ship."},
        ],
    }))
    body = client.post("/inquire", json={
        "path": "find",
        "turns": [{"speaker": "member", "text": "a ship sinks"}],
    }).json()
    assert [book["title"] for book in body["books"]] == ["Dead Wake"]
    assert body["reply"] == "Here is Dead Wake."
    assert "Perfect Storm" not in body["reply"]


def test_inquire_returns_the_reply_and_cleaned_books(use_model):
    app.dependency_overrides[get_search] = lambda: Pages("Dead Wake by Erik Larson")
    dead_wake = {"title": "Dead Wake", "author": "Erik Larson", "year": 2015, "reason": "r"}
    lowercase_copy = {"title": "dead wake", "author": "erik larson", "year": 2015, "reason": "r"}
    use_model(answers({
        "reply": "That's Dead Wake.",
        "books": [dead_wake, lowercase_copy],
    }))
    turns = [{"speaker": "member", "text": "a ship sinks, the author is erik larson"}]
    response = client.post("/inquire", json={"path": "find", "turns": turns, "books": []})
    assert response.status_code == 200
    body = response.json()
    assert body["reply"] == "That's Dead Wake."
    assert body["session_id"] == 1
    assert body["books"] == [{
        "title": "Dead Wake",
        "author": "Erik Larson",
        "year": 2015,
        "reason": "r",
        "page_count": 448,
        "isbn": "9780804194617",
        "open_library_description": USABLE,
        "summary": "The Lusitania sinks on its last crossing.",
        "summary_source": "open_library",
        "source_label": "Summary rewritten from the Open Library description.",
        "open_library_url": "https://openlibrary.org/works/OL27448W",
        "found_via_url": None,
        "found_via_site": None,
    }]


def test_embeddings_are_written_when_the_book_is_saved(use_model, library):
    app.dependency_overrides[get_search] = lambda: Pages("Dead Wake by Erik Larson")
    use_model(answers({
        "reply": "That's Dead Wake.",
        "books": [{"title": "Dead Wake", "author": "Erik Larson", "year": 2015, "reason": "A ship sinks."}],
    }))
    turns = [{"speaker": "member", "text": "a ship sinks, the author is erik larson"}]
    found = client.post("/inquire", json={"path": "find", "turns": turns, "books": []})
    assert found.status_code == 200
    assert library.search("a ship sinks, the author is erik larson") == []
    assert library.search(USABLE) == []
    book = found.json()["books"][0]
    saved = client.post("/nominations", json={
        "session_id": found.json()["session_id"],
        "title": book["title"],
        "author": book["author"],
        "page_count": book["page_count"],
        "isbn": book["isbn"],
        "open_library_description": book["open_library_description"],
        "member_description": book["summary"],
    })
    assert saved.status_code == 200
    assert any(
        hit.source == "member_typed"
        for hit in library.search("a ship sinks, the author is erik larson")
    )
    assert any(hit.source == "open_library" for hit in library.search(USABLE))
    assert any(hit.source == "member_saved" for hit in library.search(book["summary"]))


def _prompts(seen: list[str]) -> FunctionModel:
    """Record each prompt the finder sends, then answer with no books."""

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen.extend(
            str(part.content) for message in messages for part in message.parts if part.part_kind == "user-prompt"
        )
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"reply": "Tell me more.", "books": []})])

    return FunctionModel(respond)


def test_the_finder_is_told_a_book_near_the_clue_is_on_the_shelf(use_model, library):
    dead_wake = CatalogRecord("Dead Wake", "Erik Larson", 2015, 448, None, USABLE)
    library.save_nomination(None, dead_wake, "A ship sinks on its last crossing.")
    seen: list[str] = []
    use_model(_prompts(seen))
    turns = [
        {"speaker": "member", "text": "a ship sinks"},
        {"speaker": "finder", "text": "Anything else?"},
        {"speaker": "member", "text": "its last crossing"},
    ]
    assert client.post("/inquire", json={"path": "find", "turns": turns, "books": []}).status_code == 200
    assert "Already on the shelf, closest to the member's words:\n- Dead Wake by Erik Larson" in seen[0]


def test_a_reply_that_names_a_shelf_book_without_a_card_is_kept(use_model, library):
    sparrow = CatalogRecord("The Sparrow", "Mary Doria Russell", 1996, 408, None, None)
    library.save_nomination(None, sparrow, "A priest goes to an alien world for first contact.")
    faber = CatalogRecord("The Book of Strange New Things", "Michel Faber", 2014, 500, None, USABLE)
    app.dependency_overrides[get_catalog] = lambda: ConfirmingCatalog({("faber", "faber"): faber})
    reply = "Try The Book of Strange New Things. The Sparrow is already on the shelf."
    use_model(answers({
        "reply": reply,
        "books": [
            {"title": "The Book of Strange New Things", "author": "Michel Faber", "year": 2014, "reason": "r"},
            {"title": "The Sparrow", "author": "Mary Doria Russell", "year": 1996, "reason": "On the shelf."},
        ],
    }))
    turns = [{"speaker": "member", "text": "a priest goes to an alien world for first contact"}]
    body = client.post("/inquire", json={"path": "suggest", "turns": turns, "books": []}).json()
    assert [book["title"] for book in body["books"]] == ["The Book of Strange New Things"]
    assert body["reply"] == reply


def test_a_reply_about_a_shelf_book_alone_is_kept(use_model, library):
    sparrow = CatalogRecord("The Sparrow", "Mary Doria Russell", 1996, 408, None, None)
    library.save_nomination(None, sparrow, "A priest goes to an alien world for first contact.")
    app.dependency_overrides[get_catalog] = lambda: ConfirmingCatalog({})
    reply = "That sounds like The Sparrow, and it is already on the shelf."
    use_model(answers({
        "reply": reply,
        "books": [{"title": "The Sparrow", "author": "Mary Doria Russell", "year": 1996, "reason": "r"}],
    }))
    turns = [{"speaker": "member", "text": "a priest goes to an alien world for first contact"}]
    body = client.post("/inquire", json={"path": "find", "turns": turns, "books": []}).json()
    assert body["books"] == []
    assert body["reply"] == reply


def test_a_failed_shelf_check_still_answers(use_model, library, monkeypatch):
    def broken(query: str) -> list[object]:
        raise ValueError("embeddings are down")

    monkeypatch.setattr(library, "search_nominations", broken)
    seen: list[str] = []
    use_model(_prompts(seen))
    turns = [{"speaker": "member", "text": "a ship sinks"}]
    response = client.post("/inquire", json={"path": "find", "turns": turns, "books": []})
    assert response.status_code == 200
    assert "Already on the shelf, closest to the member's words:\n(none)" in seen[0]


def test_saving_dead_wake_adds_it_to_the_nomination_list(use_model):
    app.dependency_overrides[get_search] = lambda: Pages("Dead Wake by Erik Larson")
    use_model(answers({
        "reply": "That's Dead Wake.",
        "books": [{"title": "Dead Wake", "author": "Erik Larson", "year": 2015, "reason": "A ship sinks."}],
    }))
    turns = [{"speaker": "member", "text": "a ship sinks, the author is erik larson"}]
    found = client.post("/inquire", json={"path": "find", "turns": turns, "books": []})
    book = found.json()["books"][0]
    saved = client.post("/nominations", json={
        "session_id": found.json()["session_id"],
        "title": book["title"],
        "author": book["author"],
        "page_count": book["page_count"],
        "isbn": book["isbn"],
        "open_library_description": book["open_library_description"],
        "member_description": book["summary"],
    })
    assert saved.status_code == 200
    listed = client.get("/nominations")
    assert listed.status_code == 200
    assert listed.json() == [{
        "id": 1,
        "title": "Dead Wake",
        "author": "Erik Larson",
        "page_count": 448,
        "member_description": "The Lusitania sinks on its last crossing.",
    }]


def test_blood_music_is_offered_only_when_open_library_returns_it(use_model, library):
    blood = CatalogRecord(
        "Blood Music",
        "Greg Bear",
        1985,
        262,
        "9781857987621",
        "A scientist injects himself with intelligent cells, and they remake him completely.",
    )
    app.dependency_overrides[get_catalog] = lambda: ConfirmingCatalog({
        ("blood music", "greg bear"): blood,
    })
    app.dependency_overrides[get_search] = lambda: Pages(
        "Blood Music by Greg Bear",
        "The Bear and the Nightingale by Katherine Arden",
    )
    use_model(answers({
        "reply": "Maybe one of these.",
        "books": [
            {"title": "Blood Music", "author": "Greg Bear", "year": 1985, "reason": "Biology."},
            {"title": "The Bear and the Nightingale", "author": "Katherine Arden", "year": 2017, "reason": "Bear."},
        ],
    }))
    turns = [{"speaker": "member", "text": "author's name was greg something, the title had bear in it"}]
    response = client.post("/inquire", json={"path": "find", "turns": turns, "books": []})
    assert response.status_code == 200
    titles = [book["title"] for book in response.json()["books"]]
    assert titles == ["Blood Music"]
    assert "Nightingale" not in response.json()["reply"]
    assert library.nominations() == []


def test_a_miss_asks_for_more_and_offers_no_book(use_model):
    app.dependency_overrides[get_catalog] = lambda: ConfirmingCatalog({})
    app.dependency_overrides[get_search] = lambda: Pages(
        "The Bear and the Nightingale by Katherine Arden"
    )
    use_model(TestModel(custom_output_args={
        "reply": "That might be The Bear and the Nightingale.",
        "books": [{"title": "The Bear and the Nightingale", "author": "Katherine Arden", "year": 2017, "reason": "Bear."}],
    }))
    turns = [{"speaker": "member", "text": "the title had bear in it"}]
    response = client.post("/inquire", json={"path": "find", "turns": turns, "books": []})
    assert response.status_code == 200
    assert response.json()["books"] == []
    assert response.json()["reply"] == ASK_FOR_MORE


def test_a_suggestion_shows_at_most_three_books_named_in_the_results(use_model, library):
    hits = [
        SearchHit("Space Romance Books", "https://example.com/a", "Polaris Rising by Jessie Mihalik"),
        SearchHit("Lists", "https://example.com/b", "Winter's Orbit by Everina Maxwell"),
        SearchHit("More", "https://example.com/c", "Ocean's Echo by Everina Maxwell"),
        SearchHit("Again", "https://example.com/d", "The Red Scholar's Wake by Aliette de Bodard"),
    ]
    class Listing:
        def search(self, query: str) -> list[SearchHit]:
            assert query == "space romance"
            return hits

    app.dependency_overrides[get_catalog] = lambda: ConfirmingCatalog()
    app.dependency_overrides[get_search] = lambda: Listing()
    use_model(answers({
        "reply": "Here are three.",
        "books": [
            {"title": "Polaris Rising", "author": "Jessie Mihalik", "year": 2019, "reason": "A romance on a ship."},
            {"title": "Winter's Orbit", "author": "Everina Maxwell", "year": 2021, "reason": "An arranged marriage."},
            {"title": "Ocean's Echo", "author": "Everina Maxwell", "year": 2022, "reason": "Two people on a ship."},
        ],
    }, web="space romance"))
    response = client.post("/inquire", json={
        "path": "suggest",
        "turns": [{"speaker": "member", "text": "space romance"}],
        "books": [{"title": "Old Card", "author": "Someone", "year": 2000, "reason": "Earlier."}],
    })
    assert response.status_code == 200
    body = response.json()
    assert [book["title"] for book in body["books"]] == ["Polaris Rising", "Winter's Orbit", "Ocean's Echo"]
    assert body["reply"] == "Here are three."
    assert ("space romance", "books came back") in [row[1:] for row in library.searches]


def test_a_follow_up_drops_the_books_already_shown(use_model):
    class Listing:
        def search(self, query: str) -> list[SearchHit]:
            return [
                SearchHit("List", "https://example.com/a", "Solaris by Stanislaw Lem"),
                SearchHit("More", "https://example.com/b", "Blindsight by Peter Watts"),
            ]

    app.dependency_overrides[get_search] = lambda: Listing()
    use_model(answers({
        "reply": "Here are two.",
        "books": [
            {"title": "Solaris", "author": "Stanislaw Lem", "year": 1961, "reason": "A contact story."},
            {"title": "Blindsight", "author": "Peter Watts", "year": 2006, "reason": "A stranger contact."},
        ],
    }))
    response = client.post("/inquire", json={
        "path": "suggest",
        "turns": [
            {"speaker": "member", "text": "science fiction with aliens"},
            {"speaker": "member", "text": "make them less conventional"},
        ],
        "books": [{"title": "Solaris", "author": "Stanislaw Lem", "year": 1961, "reason": "Earlier."}],
    })
    assert response.status_code == 200
    assert [book["title"] for book in response.json()["books"]] == ["Blindsight"]


def test_jacket_summaries_are_written_at_the_same_time(use_model):
    started: list[float] = []
    finished: list[float] = []

    async def timed(
        title: str, author: str, member_text: str, description: str | None, model: Model
    ) -> tuple[str, str]:
        started.append(time.monotonic())
        await asyncio.sleep(0.05)
        finished.append(time.monotonic())
        return f"About {title}.", "open_library"

    app.dependency_overrides[get_summarizer] = lambda: timed
    app.dependency_overrides[get_search] = lambda: Pages(
        "Polaris Rising by Jessie Mihalik",
        "Winter's Orbit by Everina Maxwell",
        "Ocean's Echo by Everina Maxwell",
    )
    use_model(answers({
        "reply": "Here are three.",
        "books": [
            {"title": "Polaris Rising", "author": "Jessie Mihalik", "year": 2019, "reason": "A romance."},
            {"title": "Winter's Orbit", "author": "Everina Maxwell", "year": 2021, "reason": "An arranged match."},
            {"title": "Ocean's Echo", "author": "Everina Maxwell", "year": 2022, "reason": "Two people."},
        ],
    }))
    response = client.post("/inquire", json={
        "path": "suggest",
        "turns": [{"speaker": "member", "text": "space romance"}],
        "books": [],
    })
    assert response.status_code == 200
    assert [book["summary"] for book in response.json()["books"]] == [
        "About Polaris Rising.",
        "About Winter's Orbit.",
        "About Ocean's Echo.",
    ]
    assert started and max(started) < min(finished)


def test_a_suggestion_reply_keeps_a_count_that_matches_the_cards(use_model):
    class OneHit:
        def search(self, query: str) -> list[SearchHit]:
            return [SearchHit("List", "https://example.com", "Winter's Orbit by Everina Maxwell")]

    app.dependency_overrides[get_search] = lambda: OneHit()
    use_model(answers({
        "reply": "Here is one you could nominate.",
        "books": [{"title": "Winter's Orbit", "author": "Everina Maxwell", "year": 2021, "reason": "A romance."}],
    }))
    response = client.post("/inquire", json={
        "path": "suggest",
        "turns": [{"speaker": "member", "text": "space romance"}],
        "books": [],
    })
    assert response.status_code == 200
    assert response.json()["reply"] == "Here is one you could nominate."
    assert [book["title"] for book in response.json()["books"]] == ["Winter's Orbit"]


def test_a_failed_web_search_asks_for_more_and_stores_down(use_model, library):
    class DownSearch:
        def search(self, query: str) -> list[SearchHit]:
            raise SearchUnavailable("down")

    app.dependency_overrides[get_search] = lambda: DownSearch()
    use_model(answers({"reply": "", "books": []}, web="space romance", catalog=False))
    response = client.post("/inquire", json={
        "path": "suggest",
        "turns": [{"speaker": "member", "text": "space romance"}],
        "books": [],
    })
    assert response.status_code == 200
    assert response.json()["books"] == []
    assert response.json()["reply"] == SUGGEST_ASK_FOR_MORE
    assert library.searches[0][1:] == ("space romance", "down")


def _progress_events(payload: dict[str, object]) -> list[dict[str, object]]:
    with client.stream("POST", "/inquire/progress", json=payload) as response:
        assert response.status_code == 200
        return [json.loads(line) for line in response.iter_lines() if line]


def test_the_search_names_each_step_before_the_cards(use_model):
    app.dependency_overrides[get_search] = lambda: Pages("Dead Wake by Erik Larson")
    use_model(answers({
        "reply": "That's Dead Wake.",
        "books": [{"title": "Dead Wake", "author": "Erik Larson", "year": 2015, "reason": "A ship sinks."}],
    }))
    events = _progress_events({
        "path": "find",
        "turns": [{"speaker": "member", "text": "a ship sinks, the author is erik larson"}],
        "books": [],
    })
    assert [event["status"] for event in events if "status" in event] == [
        "Searching for Dead Wake Erik Larson",
        "The cauldron reveals 1 book. Consulting the archives.",
    ]
    assert events[-1]["result"]["books"][0]["title"] == "Dead Wake"


def test_a_search_with_no_pages_stops_after_searching(use_model):
    use_model(answers({"reply": "Nothing yet.", "books": []}, web="space romance", catalog=False))
    events = _progress_events({
        "path": "suggest",
        "turns": [{"speaker": "member", "text": "space romance"}],
        "books": [],
    })
    assert [event["status"] for event in events if "status" in event] == [
        "Searching for space romance",
    ]
    assert events[-1]["result"]["books"] == []


def test_a_close_title_is_taken_from_open_library_and_skips_the_web(use_model):
    hits = [
        CatalogHit("Terraformers", "Annalee Newitz", 2023, (), 338, None, None),
        CatalogHit("Terraformers", "George Willson", 2013, (), 320, None, None),
        CatalogHit("The Terraformers", "Stone Waters MD", 2023, (), 100, None, None),
    ]

    class TitleCatalog(ConfirmingCatalog):
        def search_fields(self, *, title=None, author=None, subject=None):
            return hits

    web = Pages("Terraformer by Colleen Houck")
    app.dependency_overrides[get_catalog] = lambda: TitleCatalog()
    app.dependency_overrides[get_search] = lambda: web
    use_model(answers({
        "reply": "These came back.",
        "books": [
            {"title": "Terraformers", "author": "Annalee Newitz", "year": 2023, "reason": "One."},
            {"title": "Terraformers", "author": "George Willson", "year": 2013, "reason": "Two."},
            {"title": "The Terraformers", "author": "Stone Waters MD", "year": 2023, "reason": "Three."},
        ],
    }))
    response = client.post("/inquire", json={
        "path": "find",
        "turns": [{"speaker": "member", "text": "terraformer"}],
        "books": [],
    })
    assert response.status_code == 200
    assert web.queries == []
    assert [book["title"] for book in response.json()["books"]] == [
        "Terraformers",
        "Terraformers",
        "The Terraformers",
    ]
    assert response.json()["reply"] == "These came back."


def test_a_find_keeps_a_title_the_pages_name(use_model):
    web = Pages("Dead Wake by Erik Larson")
    app.dependency_overrides[get_catalog] = lambda: ConfirmingCatalog({
        ("dead wake", "erik larson"): CatalogRecord(
            "Dead Wake", "Erik Larson", 2015, 448, "9780804194617", USABLE
        ),
    })
    app.dependency_overrides[get_search] = lambda: web
    use_model(answers({
        "reply": "That's Dead Wake.",
        "books": [
            {"title": "Dead Wake", "author": "Erik Larson", "year": 2015, "reason": "A ship sinks."},
            {"title": "The Perfect Storm", "author": "Sebastian Junger", "year": 1997, "reason": "A ship."},
        ],
    }, web="a ship sinks, the author is erik larson"))
    response = client.post("/inquire", json={
        "path": "find",
        "turns": [{"speaker": "member", "text": "a ship sinks, the author is erik larson"}],
        "books": [],
    })
    assert response.status_code == 200
    assert web.queries == ["a ship sinks, the author is erik larson"]
    assert [book["title"] for book in response.json()["books"]] == ["Dead Wake"]


def test_a_newest_find_keeps_the_title_on_the_page(use_model):
    app.dependency_overrides[get_catalog] = lambda: ConfirmingCatalog()
    app.dependency_overrides[get_search] = lambda: Pages("Wind and Truth by Brandon Sanderson")
    use_model(answers({
        "reply": "That would be Wind and Truth.",
        "books": [{
            "title": "Wind and Truth",
            "author": "Brandon Sanderson",
            "year": 2024,
            "reason": "The latest archive book.",
        }],
    }))
    response = client.post("/inquire", json={
        "path": "find",
        "turns": [{"speaker": "member", "text": "Brandon Sanderson's newest one"}],
        "books": [],
    })
    assert response.status_code == 200
    assert [book["title"] for book in response.json()["books"]] == ["Wind and Truth"]
    assert "cutoff" not in response.json()["reply"]


def test_a_suggest_miss_asks_about_the_kind_of_book(use_model):
    app.dependency_overrides[get_catalog] = lambda: ConfirmingCatalog({})
    use_model(TestModel(custom_output_args={
        "reply": "A space romance could be one of these.",
        "books": [{"title": "The Long Way", "author": "Becky Chambers", "year": 2014, "reason": "Space."}],
    }))
    turns = [{"speaker": "member", "text": "space romance"}]
    response = client.post("/inquire", json={"path": "suggest", "turns": turns, "books": []})
    assert response.status_code == 200
    assert response.json()["books"] == []
    assert response.json()["reply"] == SUGGEST_ASK_FOR_MORE


def test_a_closed_meeting_keeps_the_saved_list_and_reports_the_error(use_model, library):
    first = client.post("/nominations", json={
        "title": "Dead Wake",
        "author": "Erik Larson",
        "page_count": 448,
        "member_description": "The club should read how that ship went down.",
    })
    assert first.status_code == 200
    library.accepting = False
    rejected = client.post("/nominations", json={
        "title": "Blood Music",
        "author": "Greg Bear",
        "member_description": "A different book.",
    })
    assert rejected.status_code == 400
    assert rejected.json()["detail"] == CLOSED_MEETING
    listed = client.get("/nominations").json()
    assert listed == [{
        "id": 1,
        "title": "Dead Wake",
        "author": "Erik Larson",
        "page_count": 448,
        "member_description": "The club should read how that ship went down.",
    }]


def test_a_missing_title_keeps_the_saved_list(library):
    client.post("/nominations", json={
        "title": "Dead Wake",
        "author": "Erik Larson",
        "member_description": "Keep this.",
    })
    rejected = client.post("/nominations", json={
        "title": "  ",
        "author": "Erik Larson",
        "member_description": "Should not replace it.",
    })
    assert rejected.status_code == 400
    assert library.nominations()[0].member_description == "Keep this."


def test_meaning_search_returns_a_stored_description(library):
    client.post("/nominations", json={
        "title": "Brave New World",
        "author": "Aldous Huxley",
        "open_library_description": "A controlled society assigns people to castes and bans old books.",
        "member_description": "A controlled society assigns people to castes and bans old books.",
    })
    response = client.post("/similar", json={"query": "a book about a controlled society"})
    assert response.status_code == 200
    bodies = [hit["body"] for hit in response.json()]
    assert any("controlled society" in body for body in bodies)


def test_nomination_search_finds_a_book_by_what_the_member_typed(library):
    for _ in range(5):
        session_id = library.begin_session("space romance")
        client.post("/nominations", json={
            "session_id": session_id,
            "title": "The Stars Are Legion",
            "author": "Kameron Hurley",
            "member_description": "Looks like a good story.",
        })
    response = client.post("/nominations/search", json={"query": "space romance"})
    assert response.status_code == 200
    books = response.json()
    assert len(books) == 5
    assert books[0] == {
        "id": 1,
        "title": "The Stars Are Legion",
        "author": "Kameron Hurley",
        "page_count": None,
        "member_description": "Looks like a good story.",
    }


def test_nomination_search_lists_a_book_once_with_the_saved_description(library):
    description = "A controlled society assigns people to castes and bans old books."
    client.post("/nominations", json={
        "title": "Brave New World",
        "author": "Aldous Huxley",
        "page_count": 311,
        "open_library_description": description,
        "member_description": description,
    })
    client.post("/nominations", json={
        "title": "Dead Wake",
        "author": "Erik Larson",
        "member_description": "A ship sinks off the coast of Ireland.",
    })
    response = client.post("/nominations/search", json={"query": "a book about a controlled society"})
    assert response.status_code == 200
    assert response.json() == [{
        "id": 1,
        "title": "Brave New World",
        "author": "Aldous Huxley",
        "page_count": 311,
        "member_description": description,
    }]
    unrelated = client.post("/nominations/search", json={"query": "a recipe for banana bread with walnuts"})
    assert unrelated.json() == []


def test_nomination_search_finds_a_book_by_its_author_or_title(library):
    client.post("/nominations", json={
        "title": "Blood Music",
        "author": "Greg Bear",
        "member_description": "I couldn't put this down.",
    })
    client.post("/nominations", json={
        "title": "Dead Wake",
        "author": "Erik Larson",
        "member_description": "A ship sinks off the coast of Ireland.",
    })
    by_author = client.post("/nominations/search", json={"query": "greg"})
    assert [book["title"] for book in by_author.json()] == ["Blood Music"]
    by_title = client.post("/nominations/search", json={"query": "dead wake"})
    assert [book["title"] for book in by_title.json()] == ["Dead Wake"]


def test_inquire_rejects_a_request_ending_with_the_finder(use_model):
    turns = [{"speaker": "finder", "text": "Which book?"}]
    response = client.post("/inquire", json={"path": "find", "turns": turns})
    assert response.status_code == 422


def test_inquire_answers_502_when_the_model_output_never_validates(use_model):
    app.dependency_overrides[get_search] = lambda: Pages("Some Book")
    use_model(TestModel(custom_output_args={"reply": "x", "books": "not a list"}))
    turns = [{"speaker": "member", "text": "hi"}]
    response = client.post("/inquire", json={"path": "find", "turns": turns})
    assert response.status_code == 502
    assert response.json() == {"detail": "The book finder model is unavailable."}


def test_a_follow_up_with_no_new_book_shows_the_model_reply(use_model):
    app.dependency_overrides[get_catalog] = lambda: ConfirmingCatalog({})
    reply = "I read that on a Stack Exchange question about colored tower levels."
    use_model(answers({"reply": reply, "books": []}))
    turns = [
        {"speaker": "member", "text": "a 90s book with magic tied to colored gems"},
        {"speaker": "finder", "text": "Here is The Seventh Tower."},
        {"speaker": "member", "text": "do you have a source for this?"},
    ]
    response = client.post("/inquire", json={"path": "suggest", "turns": turns, "books": []})
    assert response.status_code == 200
    assert response.json()["books"] == []
    assert response.json()["reply"] == reply


def test_a_follow_up_about_a_book_already_on_the_page_shows_the_model_reply(use_model):
    app.dependency_overrides[get_catalog] = lambda: ConfirmingCatalog({})
    reply = "The Fall came from a Wikipedia page about Garth Nix's series."
    use_model(answers({"reply": reply, "books": [
        {"title": "The Fall", "author": "Garth Nix", "year": 2000, "reason": "Already shown."},
    ]}, catalog=False, web="the fall garth nix"))
    response = client.post("/inquire", json={
        "path": "suggest",
        "turns": [
            {"speaker": "member", "text": "magic tied to colored gems, the hero falls"},
            {"speaker": "finder", "text": "Here is The Fall."},
            {"speaker": "member", "text": "do you have a source for this?"},
        ],
        "books": [{"title": "The Fall", "author": "Garth Nix", "year": 2000, "reason": "Fits."}],
    })
    assert response.status_code == 200
    assert response.json()["books"] == []
    assert response.json()["reply"] == reply


def test_a_blank_description_is_not_saved(use_model, library):
    first = client.post("/nominations", json={
        "title": "Dead Wake",
        "author": "Erik Larson",
        "page_count": 448,
        "member_description": "The club should read how that ship went down.",
    })
    assert first.status_code == 200
    response = client.post("/nominations", json={
        "title": "See Me",
        "author": "Nicholas Sparks",
        "page_count": 486,
        "member_description": "   ",
    })
    assert response.status_code == 400
    assert "your own words" in response.json()["detail"]
    assert client.get("/nominations").json() == [{
        "id": 1,
        "title": "Dead Wake",
        "author": "Erik Larson",
        "page_count": 448,
        "member_description": "The club should read how that ship went down.",
    }]


def test_the_description_box_starts_with_the_summary_to_keep_or_rewrite():
    page = client.get("/").text
    assert 'id="nomination-reference"' not in page
    assert "keep this summary or write your own" in page
    assert 'querySelector("#nomination-summary").value = book.summary || "";' in page


def test_traces_are_flushed_when_the_app_stops(monkeypatch):
    flushed: list[bool] = []
    monkeypatch.setattr(telemetry.logfire, "force_flush", lambda: flushed.append(True))
    stopping = FastAPI()
    telemetry.instrument_app(stopping)
    with TestClient(stopping):
        pass
    assert flushed == [True]


def test_a_request_marked_not_sampled_upstream_is_still_traced():
    traced = FastAPI()

    @traced.get("/")
    def home() -> dict[str, bool]:
        return {"recording": trace.get_current_span().is_recording()}

    telemetry.instrument_app(traced)
    unsampled = "00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-00"
    response = TestClient(traced).get("/", headers={"traceparent": unsampled})
    assert response.json() == {"recording": True}


def test_a_reply_that_says_a_dropped_book_is_shown_loses_that_sentence(use_model):
    app.dependency_overrides[get_catalog] = lambda: ConfirmingCatalog()
    use_model(answers({
        "reply": "That settles it. The 1970 original is shown above.",
        "books": [
            {"title": "Dead Wake", "author": "Erik Larson", "year": 2015, "reason": "It does not fit, so leave it out."},
        ],
    }))
    body = client.post("/inquire", json={
        "path": "find",
        "turns": [{"speaker": "member", "text": "a ship sinks"}],
    }).json()
    assert body["books"] == []
    assert body["reply"] == "That settles it."


def test_both_pages_share_the_wizard_look_and_theme_switch():
    css = client.get("/theme.css")
    script = client.get("/theme.js")
    assert css.headers["content-type"].startswith("text/css")
    assert ':root[data-theme="light"]' in css.text
    assert script.headers["content-type"].startswith("text/javascript")
    assert "bookfinder-theme" in script.text
    for path in ("/", "/saved"):
        page = client.get(path).text
        assert '<link rel="stylesheet" href="/theme.css" />' in page
        assert '<script src="/theme.js"></script>' in page
        assert 'id="theme-toggle"' in page


def test_the_shelf_is_a_bookcase_sorted_by_gems():
    page = client.get("/saved").text
    for sort in ("title", "author", "newest"):
        assert f'data-sort="{sort}"' in page
    assert "writing-mode: vertical-rl" in page
    assert 'id="shelf-left"' in page
    assert 'id="shelf-right"' in page
    assert 'id="book-note"' in page


def test_the_front_screen_forks_to_a_guide_with_its_own_lines():
    page = client.get("/").text
    assert 'id="crossroads"' in page
    assert 'data-guide="wizard"' in page and 'data-guide="librarian"' in page
    assert "Magic bookshop" in page and "Library" in page
    for line in (
        "Oh, hello, dear! A reader, how wonderful! Do you have a book in mind, or shall I pull a few of my favorites for you?",
        "I think you'll love this one", "I think you'll love one of these",
        "Here we are! Found it in the stacks.", "Hmm... it's on the tip of my tongue...",
    ):
        assert line in page
    assert 'guide: document.documentElement.dataset.guide === "librarian" ? "librarian" : "wizard"' in page
    assert "bookfinder-guide" in client.get("/theme.js").text


def test_the_finder_tab_is_called_guide_and_remembers_the_guide_in_the_tab():
    for path in ("/", "/saved"):
        page = client.get(path).text
        assert ">Guide</" in page
        assert ">Finder</" not in page
        assert 'class="tool corner"' in page
    finder = client.get("/").text
    assert 'sessionStorage.getItem(ROOM_KEY)' in finder
    assert 'id="new-search" class="btn quiet new-search"' in finder


def test_the_message_box_grows_and_enter_sends():
    page = client.get("/").text
    assert '<textarea\n          id="text"' in page
    assert 'event.key === "Enter" && !event.shiftKey' in page
    assert "bar.requestSubmit()" in page


def _new_summary(text: str) -> Callable[..., object]:
    async def fake(title: str, author: str, description: str | None, previous: str, model: Model) -> tuple[str, str]:
        return text, "open_library"

    return fake


def test_the_form_can_ask_for_a_new_description():
    app.dependency_overrides[get_model] = lambda: TestModel()
    app.dependency_overrides[get_new_summarizer] = lambda: _new_summary("A fresh jacket.")
    try:
        response = client.post(
            "/summary/new",
            json={"title": "Dead Wake", "author": "Erik Larson", "open_library_description": USABLE, "previous": "Old."},
        )
    finally:
        app.dependency_overrides.pop(get_model, None)
        app.dependency_overrides.pop(get_new_summarizer, None)
    assert response.status_code == 200
    assert response.json() == {"summary": "A fresh jacket."}


def test_no_new_description_is_a_502_that_keeps_the_box():
    app.dependency_overrides[get_model] = lambda: TestModel()
    app.dependency_overrides[get_new_summarizer] = lambda: _new_summary("")
    try:
        response = client.post("/summary/new", json={"title": "Dead Wake", "author": "Erik Larson"})
    finally:
        app.dependency_overrides.pop(get_model, None)
        app.dependency_overrides.pop(get_new_summarizer, None)
    assert response.status_code == 502
    assert response.json()["detail"] == "No new description this time. Yours is unchanged."


def test_the_new_description_route_uses_the_summary_agent_with_a_fake_model():
    app.dependency_overrides[get_model] = lambda: TestModel(custom_output_args={"summary": "A ship's last crossing."})
    with override_allow_model_requests(False):
        try:
            response = client.post(
                "/summary/new",
                json={"title": "Dead Wake", "author": "Erik Larson", "open_library_description": USABLE},
            )
        finally:
            app.dependency_overrides.pop(get_model, None)
    assert response.json() == {"summary": "A ship's last crossing."}


def test_a_book_without_an_open_library_description_gets_no_new_description():
    app.dependency_overrides[get_model] = lambda: TestModel()
    with override_allow_model_requests(False):
        try:
            response = client.post("/summary/new", json={"title": "Hidden Empire", "author": "Kevin J. Anderson"})
        finally:
            app.dependency_overrides.pop(get_model, None)
    assert response.status_code == 422
    assert response.json()["detail"].startswith("Open Library has no description")


def test_the_description_box_has_a_regenerate_icon():
    page = client.get("/").text
    assert 'id="regenerate"' in page
    assert 'aria-label="Regenerate description"' in page
    assert 'title="Regenerate description"' in page
    assert page.index('id="nomination-summary"') < page.index('id="regenerate"') < page.index('id="nomination-error"')
    assert "Stirring the cauldron" in page
    assert 'regenerateButton.hidden = book.summary_source !== "open_library";' in page
    assert "brew" not in page.lower().replace("brewing", "")


def test_a_database_failure_ends_the_progress_stream_with_an_error(use_model, library):
    class BrokenStore(MemoryLibrary):
        def begin_session(self, request: str) -> int:
            raise psycopg.OperationalError("the database is down")

    app.dependency_overrides[get_store] = lambda: BrokenStore()
    use_model(answers({"reply": "Nothing yet.", "books": []}))
    events = _progress_events({
        "path": "find",
        "turns": [{"speaker": "member", "text": "a ship sinks"}],
        "books": [],
    })
    assert events[-1] == {"error": "unavailable"}


def test_the_front_page_says_either_guide_can_find_any_book():
    page = client.get("/").text
    assert '<h2 id="crossroads-title">Choose your guide</h2>' in page
    assert "Both guides can find any book." in page


def test_voice_chat_is_off_unless_switched_on():
    page = client.get("/").text
    assert 'id="mic"' in page
    assert 'id="voice-mute"' in page
    mic = page[page.index('id="mic"'):page.index('id="send"')]
    assert "hidden" in mic
    mute = page[page.index('id="voice-mute"'):page.index("</button>", page.index('id="voice-mute"'))]
    assert "hidden" in mute
    assert 'new URLSearchParams(window.location.search).get("voice")' in page
    assert 'const enabled = mode === "on" || mode === "test";' in page
    assert 'const fast = mode === "test";' in page
    assert "body: JSON.stringify({ text, guide: name, fast })" in page
    assert "voice.prefetch(lines.greeting, name);" in page
    assert "const clips = new Map();" in page
    assert "prefetchLines(Object.values(guide().followUps));" in page
    assert "prefetchLines(guide().heard[state.path]);" in page
    assert "window.SpeechRecognition || window.webkitSpeechRecognition" in page
    assert 'fetch("/speak"' in page
    assert "speechSynthesis" not in page
    credit = page[page.index('id="voice-credit"'):page.index("</p>", page.index('id="voice-credit"'))]
    assert "hidden" in credit
    assert "Guide voices by elevenlabs.io" in credit


def test_the_guide_speaks_up_before_the_answer_without_telling_the_finder():
    page = html.unescape(client.get("/").text)
    assert "Oh, excellent! Let me pull some books from the shelf for you!" in page
    assert "Oh, excellent! Let me conjure a few books for you." in page
    aside = page[page.index("function aside(text)"):page.index("function sayHeard()")]
    assert "state.turns" not in aside
    assert "readBack(event.status);" in page
    assert 'const SEARCHING = "Searching for ";' in page
    assert page.index("sayHeard();") < page.index("const answer = await inquire();")
    assert 'if (classes.split(" ").includes("model")) {\n          voice.speakInParts(spoken, bubble);\n        } else if (classes.split(" ").includes("finder")) {\n          voice.speak(spoken, false, bubble);' in page
    assert 'addBubble(answer.reply, "finder model", spokenReply(answer.reply, answer.books));' in page
    assert "voice.speak(guide().greeting, false, greeting);" in page
    assert page.count("startSearch(true)") == 2
    assert 'id="voice-skip"' not in page
    assert "const skip = holder ? skipButton(asked ? quiet : () => skipBubble(holder)) : null;" in page
    assert "if (sound === null || skipped.has(holder)) {" in page
    assert "skip?.remove();" in page
    assert 'speak(chunk, true, button.closest(".card"));' in page
    assert "card.append(voice.readButton(book));" in page
    assert "button.hidden = !enabled;" in page


def test_the_answer_is_read_a_sentence_at_a_time_within_the_spoken_limit():
    page = client.get("/").text
    assert f"const MAX_SPOKEN_CHARS = {MAX_SPOKEN_CHARS};" in page
    assert "for (const part of answerParts(text)) {\n            speak(part, false, holder);" in page
    assert "if (kept.length && total + sentence.length + 1 > MAX_SPOKEN_CHARS) {" in page


def test_a_follow_up_line_waits_until_the_finder_starts_working():
    page = client.get("/").text
    heard = page[page.index("function sayHeard()"):page.index("const SEARCHING")]
    assert "aside(pick(guide().heard[state.path]));" in heard
    assert "state.heardLater = true;" in heard
    assert "aside(pick(guide().heard.more));" in heard
    assert "showWorking(event.status);\n              sayHeardLater();\n              readBack(event.status);" in page


def test_stop_ends_the_search_and_puts_the_message_back_to_reword():
    page = client.get("/").text
    assert '<button id="stop" class="btn" type="button" hidden' in page
    assert "stopButton.hidden = !state.waiting;" in page
    assert "signal: state.stopper.signal," in page
    unsend = page[page.index("function unsend(before, text)"):page.index("stopButton.addEventListener")]
    assert "state.turns.pop();" in unsend
    assert "textBox.value = text;" in unsend
    assert "addBubble(guide().stopped, \"finder\");" in unsend
    assert page.count("stopped: ") == 2


def _readback(phrase: str):
    async def fake(query: str, model: Model) -> str:
        return phrase if query else ""

    return fake


def test_the_guide_reads_the_search_back_in_friendly_words():
    app.dependency_overrides[get_model] = lambda: TestModel()
    app.dependency_overrides[get_readback_writer] = lambda: _readback("a book where the main character says amaze")
    try:
        response = client.post("/readback", json={"query": '"amaze" main character says book novel'})
    finally:
        app.dependency_overrides.pop(get_model, None)
        app.dependency_overrides.pop(get_readback_writer, None)
    assert response.status_code == 200
    assert response.json() == {"phrase": "a book where the main character says amaze"}


def test_only_the_first_message_is_read_back_and_never_after_the_answer():
    page = client.get("/").text
    read_back = page[page.index("async function readBack(status)"):page.index("// A response that arrives after New search")]
    assert "memberLineCount() > 1" in read_back
    assert 'fetch("/readback"' in read_back
    assert "if (phrase && state.waiting && search === state.search) {" in read_back
    assert '"${phrase}"' not in page


def test_a_card_read_starts_with_the_title_line_alone():
    page = client.get("/").text
    assert "for (const chunk of [titleLine, ...chunks(rest)]) {" in page
    assert 'prefetch(titleLine, document.documentElement.dataset.guide || "wizard");' in page
    assert "const CHUNK_CHARS = 200;" in page


def test_a_spoiler_question_gets_the_guide_line_without_the_model_or_a_look_it_up_line(use_model):
    def never(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        raise AssertionError("a spoiler question must not reach the model")

    search = EmptySearch()
    app.dependency_overrides[get_search] = lambda: search
    use_model(FunctionModel(never))
    events = _progress_events({
        "path": "find",
        "guide": "librarian",
        "turns": [
            {"speaker": "member", "text": 'one catchphrase is "Amaze, amaze, amaze!"'},
            {"speaker": "finder", "text": "That's Project Hail Mary, dear!"},
            {"speaker": "member", "text": "dies ryland grace die?"},
        ],
        "books": [{"title": "Project Hail Mary", "author": "Andy Weir", "year": 2021, "reason": "Rocky's line."}],
    })
    assert [event for event in events if "status" in event] == []
    assert events[-1]["result"]["reply"] == NO_SPOILERS["librarian"]
    assert events[-1]["result"]["books"] == []
    assert search.queries == []
