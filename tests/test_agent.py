import asyncio
import time
from collections.abc import Iterator

import pytest
from pydantic import ValidationError
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import override_allow_model_requests
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.test import TestModel

from app.agent import (
    HARNESS_INSTRUCTIONS,
    INSTRUCTIONS,
    MAX_MODEL_REPLY_CHARS,
    BookOption,
    FinderRequest,
    SearchDeps,
    answer,
    gateway_model,
    phrase_prompt,
    prompt_for,
    run_harness,
    search_open_library,
    search_web,
    suggest_prompt,
)
from app.openlibrary import CatalogUnavailable
from app.rules.books import NEWEST_NOTE
from app.rules.catalog import CatalogHit
from app.rules.conversation import MAX_FINDER_REPLY_CHARS
from app.websearch import SearchHit

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def no_real_model() -> Iterator[None]:
    with override_allow_model_requests(False):
        yield


def test_a_named_kind_of_book_has_to_be_what_the_book_is():
    assert "not a space romance" in INSTRUCTIONS


def test_a_find_phrase_searches_for_the_book_being_described():
    text = phrase_prompt(FinderRequest(path="find", turns=[member("erik larson ship")]))
    assert text == (
        "erik larson ship\nThe member is describing one book. Search for that book."
    )


def test_a_suggest_phrase_searches_for_books_of_that_kind():
    text = phrase_prompt(FinderRequest(path="suggest", turns=[member("space romance")]))
    assert text == (
        "space romance\nThe member wants books of this kind. Search for books of that kind."
    )


def test_a_find_naming_prompt_keeps_one_book_or_up_to_three():
    text = suggest_prompt(
        FinderRequest(path="find", turns=[member("greg something")]),
        [SearchHit("List", "https://example.com", "Blood Music")],
    )
    assert "one book when the pages clearly support one" in text
    assert "up to three when several are equally likely" in text


def test_a_suggest_naming_prompt_leaves_out_the_find_count():
    text = suggest_prompt(
        FinderRequest(path="suggest", turns=[member("space romance")]),
        [SearchHit("List", "https://example.com", "Polaris Rising")],
    )
    assert "equally likely" not in text


def member(text: str) -> dict[str, str]:
    return {"speaker": "member", "text": text}


def finder(text: str) -> dict[str, str]:
    return {"speaker": "finder", "text": text}


def book(title: str) -> dict[str, object]:
    return {"title": title, "author": "Author", "year": None, "reason": "r"}


def request_with(*turns: dict[str, str]) -> FinderRequest:
    return FinderRequest(path="find", turns=list(turns))


def test_prompt_names_the_path_the_conversation_in_order_and_the_current_books():
    request = FinderRequest(
        path="find",
        turns=[member("it's by Becky Chambers"), finder("Here are her best-known books."), member("it was about space travel")],
        books=[BookOption(title="A Psalm for the Wild-Built", author="Becky Chambers", year=2021, reason="r")],
    )
    prompt = prompt_for(request)
    assert "Path: find" in prompt
    assert prompt.index("it's by Becky Chambers") < prompt.index("Here are her best-known books.") < prompt.index("it was about space travel")
    assert "A Psalm for the Wild-Built" in prompt and "Becky Chambers" in prompt and "2021" in prompt


def test_prompt_shows_none_without_books_and_leaves_out_an_unknown_year():
    assert "Books shown now:\n(none)" in prompt_for(request_with(member("hi")))
    request = FinderRequest(path="suggest", turns=[member("hi")], books=[book("Dead Wake")])
    assert "- Dead Wake, Author\n" in prompt_for(request)


def test_gateway_model_reads_the_environment_when_called(monkeypatch):
    monkeypatch.setenv("LLM_API_GATEWAY", "http://gateway.test/v1")
    monkeypatch.setenv("LLM_API_TOKEN", "test-token")
    model = gateway_model()
    assert isinstance(model, OpenAIChatModel)
    assert model.model_name == "claude-haiku-5.5"
    assert model.base_url.startswith("http://gateway.test/v1")


async def test_answer_drops_repeated_and_blank_books():
    output = {"reply": "Here you go.", "books": [book("The Martian"), book("martian"), book("  ")]}
    result = await answer(request_with(member("the martian")), TestModel(custom_output_args=output))
    assert [b.title for b in result.books] == ["The Martian"]


async def test_answer_adds_the_newest_note_when_the_latest_line_asks_and_books_are_named():
    output = {"reply": "That would be Wind and Truth.", "books": [book("Wind and Truth")]}
    result = await answer(request_with(member("Brandon Sanderson's newest one")), TestModel(custom_output_args=output))
    assert result.reply == "That would be Wind and Truth. " + NEWEST_NOTE


async def test_answer_adds_no_note_without_books():
    output = {"reply": "Which author?", "books": []}
    result = await answer(request_with(member("the newest one")), TestModel(custom_output_args=output))
    assert NEWEST_NOTE not in result.reply


async def test_answer_adds_no_note_when_only_an_earlier_line_asked():
    turns = [member("Brandon Sanderson's newest one"), finder("That would be Wind and Truth."), member("yes, that one")]
    output = {"reply": "Great choice!", "books": [book("Wind and Truth")]}
    result = await answer(FinderRequest(path="find", turns=turns), TestModel(custom_output_args=output))
    assert NEWEST_NOTE not in result.reply


async def test_answer_keeps_a_longest_reply_with_the_newest_note_within_the_limit():
    output = {"reply": "x" * MAX_MODEL_REPLY_CHARS, "books": [book("Wind and Truth")]}
    result = await answer(request_with(member("the newest one")), TestModel(custom_output_args=output))
    assert result.reply.endswith(NEWEST_NOTE)
    assert len(result.reply) <= MAX_FINDER_REPLY_CHARS


async def test_answer_fails_when_the_model_keeps_replying_too_long():
    output = {"reply": "x" * (MAX_MODEL_REPLY_CHARS + 1), "books": []}
    with pytest.raises(UnexpectedModelBehavior):
        await answer(request_with(member("hi")), TestModel(custom_output_args=output))


async def test_answer_fails_when_the_model_keeps_replying_blank():
    output = {"reply": "   ", "books": []}
    with pytest.raises(UnexpectedModelBehavior):
        await answer(request_with(member("hi")), TestModel(custom_output_args=output))


@pytest.mark.parametrize("turns", [
    [],                                               # no member line
    [member("hi"), finder("Which book?")],            # last turn is the finder's
    [member("   ")],                                  # blank line
    [member("x" * 501)],                              # member line too long
    [member("hi"), finder("y" * 2001), member("ok")],  # finder reply too long
    [member(f"line {n}") for n in range(31)],         # 31 member lines
])
def test_request_is_rejected(turns):
    with pytest.raises(ValidationError):
        FinderRequest(path="find", turns=turns)


def test_request_accepts_30_member_lines_of_500_characters():
    FinderRequest(path="suggest", turns=[member("x" * 500) for _ in range(30)])


class _Catalog:
    def __init__(
        self,
        hits: list[CatalogHit],
        error: CatalogUnavailable | None = None,
        pause: float = 0,
    ) -> None:
        self.hits = hits
        self.error = error
        self.pause = pause
        self.saw = asyncio.Event()
        self.calls = 0
        self.entered = asyncio.Event()
        self.loop_ran = False
        self.last: tuple[str | None, str | None, str | None] = (None, None, None)

    def search_fields(
        self, *, title: str | None = None, author: str | None = None, subject: str | None = None
    ) -> list[CatalogHit]:
        self.calls += 1
        self.last = (title, author, subject)
        if self.pause:
            self.entered.set()
            time.sleep(self.pause)
            self.loop_ran = self.saw.is_set()
        if self.error is not None:
            raise self.error
        return list(self.hits)


class _Web:
    def __init__(self) -> None:
        self.calls = 0

    def search(self, query: str) -> list[SearchHit]:
        self.calls += 1
        return []


class _Store:
    def __init__(self) -> None:
        self.rows: list[tuple[int, str, str]] = []

    def remember_search(self, session_id: int, words: str, outcome: str) -> None:
        self.rows.append((session_id, words, outcome))


def _deps(catalog: _Catalog) -> tuple[SearchDeps, _Store]:
    store = _Store()

    async def report(message: str) -> None:
        return None

    deps = SearchDeps(
        catalog=catalog,
        web=_Web(),
        store=store,
        session_id=1,
        hits=[],
        report=report,
        calls=0,
    )
    return deps, store


def _terraform() -> CatalogHit:
    return CatalogHit("The Terraformers", "Annalee Newitz", 2023, ("Science fiction",), None, None, None)


async def test_a_book_the_tool_returned_is_kept_and_a_remembered_one_is_not():
    catalog = _Catalog([_terraform()])
    deps, _store = _deps(catalog)
    output = {
        "reply": "One of these came back.",
        "books": [
            {"title": "The Terraformers", "author": "Annalee Newitz", "year": 2023, "reason": "A novel."},
            {"title": "Blood Music", "author": "Greg Bear", "year": 1985, "reason": "Remembered."},
        ],
    }
    result = await run_harness(request_with(member("terraform")), _once(output), deps)
    assert [book.title for book in result.books] == ["The Terraformers"]


def _once(output: dict[str, object]):
    """Return one Open Library search, then the scripted final answer.

    TestModel fills optional tool arguments with blanks, so it cannot send a title.
    """

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        for message in messages:
            if any(getattr(part, "part_kind", "") == "tool-return" for part in message.parts):
                return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, output)])
        return ModelResponse(parts=[ToolCallPart("search_open_library", {"title": "terraform"})])

    return FunctionModel(respond)


def _always_search(_messages: object, _info: object) -> ModelResponse:
    return ModelResponse(parts=[ToolCallPart("search_open_library", {"title": "terraform"})])


def test_the_harness_instructions_state_the_rules_the_code_enforces():
    text = HARNESS_INSTRUCTIONS.casefold()
    assert "look a title up in open library before you name it" in text
    assert "already on the page" in text
    assert "at most three" in text
    assert "you choose which tool to call" in text
    assert "the web search is for a thin clue" in text
    assert "open library is the lookup once you know a title" in text
    assert "lacks a word the member said is in the name" in text
    library = (search_open_library.__doc__ or "").casefold()
    web = (search_web.__doc__ or "").casefold()
    assert "once you know its title" in library
    assert "a page is not a card" in web


async def test_a_blank_reply_is_not_kept():
    catalog = _Catalog([_terraform()])
    deps, _store = _deps(catalog)
    with pytest.raises(UnexpectedModelBehavior):
        await run_harness(
            request_with(member("terraform")),
            _once({"reply": "  ", "books": [
                {"title": "The Terraformers", "author": "Annalee Newitz", "year": 2023, "reason": "A novel."},
            ]}),
            deps,
        )


async def test_a_catalog_search_leaves_the_event_loop_free():
    catalog = _Catalog([_terraform()], pause=0.2)
    deps, _store = _deps(catalog)

    async def mark() -> None:
        await catalog.entered.wait()
        catalog.saw.set()

    task = asyncio.create_task(mark())
    await run_harness(
        request_with(member("terraform")), FunctionModel(_always_search), deps, limit=1
    )
    await task
    assert catalog.loop_ran


def _keep_searching(_messages: object, _info: object) -> ModelResponse:
    return ModelResponse(parts=[ToolCallPart(
        "search_open_library", {"title": "Dead Wake", "author": "Erik Larson"}
    )])


async def test_a_book_found_before_the_limit_is_shown():
    hit = CatalogHit("Dead Wake", "Erik Larson", 2015, (), None, None, None)
    catalog = _Catalog([hit])
    deps, _store = _deps(catalog)
    result = await run_harness(
        request_with(member("a ship sinks")), FunctionModel(_keep_searching), deps, limit=1
    )
    assert catalog.calls == 1
    assert [book.title for book in result.books] == ["Dead Wake"]
    assert "Dead Wake" in result.reply


async def test_the_sixth_search_does_not_call_the_client():
    catalog = _Catalog([_terraform()])
    deps, _store = _deps(catalog)
    result = await run_harness(
        request_with(member("terraform")), FunctionModel(_always_search), deps, limit=1
    )
    assert catalog.calls == 1
    assert [book.title for book in result.books] == ["The Terraformers"]


async def test_a_down_catalog_is_stored_and_the_model_still_answers():
    catalog = _Catalog([], CatalogUnavailable("down"))
    deps, store = _deps(catalog)
    result = await run_harness(
        request_with(member("terraform")), _once({"reply": "", "books": []}), deps
    )
    assert result.books == []
    assert store.rows[0][2] == "down"


async def test_the_member_line_and_the_catalog_fields_are_logged(monkeypatch):
    logged: list[tuple[str, dict[str, object]]] = []

    def info(message: str, **fields: object) -> None:
        logged.append((message, fields))

    monkeypatch.setattr("app.agent.logfire.info", info)
    catalog = _Catalog([_terraform()])
    deps, _store = _deps(catalog)
    await run_harness(request_with(member("terraform")), _once({"reply": "Kept.", "books": []}), deps)
    assert any(fields.get("line") == "terraform" for _message, fields in logged)
    title, author, subject = catalog.last
    assert any(
        fields.get("title") == (title or "")
        and fields.get("author") == (author or "")
        and fields.get("subject") == (subject or "")
        for _message, fields in logged
    )


def test_request_rejects_four_current_books_and_an_unknown_path():
    with pytest.raises(ValidationError):
        FinderRequest(path="find", turns=[member("hi")], books=[book("a"), book("b"), book("c"), book("d")])
    with pytest.raises(ValidationError):
        FinderRequest(path="browse", turns=[member("hi")])
