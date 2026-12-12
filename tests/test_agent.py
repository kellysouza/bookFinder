import asyncio
import json
import time
from collections.abc import Iterator

import httpx2
import pytest
from pydantic import ValidationError
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import override_allow_model_requests
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.anthropic import AnthropicProvider

from app.agent import (
    GUIDE_VOICES,
    HARNESS_INSTRUCTIONS,
    HARNESS_SETTINGS,
    BookOption,
    FinderRequest,
    SearchDeps,
    gateway_model,
    prompt_for,
    run_harness,
    search_open_library,
    search_web,
    shelf_lines,
    with_read_page,
)
from app.openlibrary import CatalogUnavailable
from app.rules.catalog import CatalogHit
from app.rules.conversation import MAX_HARNESS_REPLY_CHARS, MAX_REASON_CHARS
from app.websearch import SearchHit

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def no_real_model() -> Iterator[None]:
    with override_allow_model_requests(False):
        yield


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


def test_the_chosen_guide_sets_the_voice_in_the_prompt_not_the_instructions():
    assert "Voice:" not in prompt_for(request_with(member("hi")))
    wizard = prompt_for(FinderRequest(path="find", turns=[member("hi")], guide="wizard"))
    librarian = prompt_for(FinderRequest(path="find", turns=[member("hi")], guide="librarian"))
    assert wizard.endswith(GUIDE_VOICES["wizard"]) and "wizard" in wizard
    assert librarian.endswith(GUIDE_VOICES["librarian"]) and "librarian" in librarian
    assert "Voice:" not in HARNESS_INSTRUCTIONS
    with pytest.raises(ValidationError):
        FinderRequest(path="find", turns=[member("hi")], guide="pirate")


def test_shelf_lines_list_the_shelf_books_or_none():
    assert shelf_lines([]) == "Already on the shelf, closest to the member's words:\n(none)"
    assert "- Dead Wake by Erik Larson" in shelf_lines(["Dead Wake by Erik Larson"])


async def test_the_model_is_told_which_shelf_books_are_near_the_clue():
    deps, _store = _deps(_Catalog([]))
    deps.on_shelf = ["Dead Wake by Erik Larson"]
    seen: list[str] = []

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen.extend(str(part.content) for message in messages for part in message.parts if part.part_kind == "user-prompt")
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"reply": "Tell me more.", "books": []})])

    await run_harness(request_with(member("a ship sinks")), FunctionModel(respond), deps)
    assert "Already on the shelf, closest to the member's words:\n- Dead Wake by Erik Larson" in seen[0]


def test_the_instructions_say_what_to_do_with_a_book_on_the_shelf():
    text = HARNESS_INSTRUCTIONS.casefold()
    assert "tell the member it is already on the shelf" in text
    assert "offer books that are not on the shelf" in text
    assert "mention the shelf only for a book that is on it" in text
    assert "never say a book is off the shelf" in text
    assert "do not tell them to nominate or add it" in text


def test_gateway_model_sends_claude_through_the_claude_route(monkeypatch):
    monkeypatch.setenv("LLM_API_GATEWAY", "http://gateway.test/v1")
    monkeypatch.setenv("LLM_API_TOKEN", "test-token")
    model = gateway_model()
    assert isinstance(model, AnthropicModel)
    assert model.model_name == "claude-haiku-5.5"
    assert model.base_url.rstrip("/") == "http://gateway.test"


def test_gateway_model_sends_other_models_through_the_openai_route(monkeypatch):
    monkeypatch.setenv("LLM_API_GATEWAY", "http://gateway.test/v1")
    monkeypatch.setenv("LLM_API_TOKEN", "test-token")
    model = gateway_model("gemini-3.5-flash")
    assert isinstance(model, OpenAIChatModel)
    assert model.base_url.startswith("http://gateway.test/v1")


def test_the_finder_caches_its_instructions_and_the_turn_so_far():
    assert HARNESS_SETTINGS["anthropic_cache_instructions"] is True
    assert HARNESS_SETTINGS["anthropic_cache"] is True
    assert HARNESS_SETTINGS["parallel_tool_calls"] is False


def test_the_instructions_do_not_change_between_requests():
    """A cached prefix must be the same bytes every time, so nothing per-request goes in it."""
    assert "{" not in HARNESS_INSTRUCTIONS
    assert prompt_for(request_with(member("hi"))) not in HARNESS_INSTRUCTIONS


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


def _answers(*outputs: dict[str, object]) -> tuple[FunctionModel, list[int]]:
    """Return one Open Library search, then each scripted answer in turn, and count the answers."""
    asked = [0]

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        searched = any(
            getattr(part, "part_kind", "") == "tool-return" for message in messages for part in message.parts
        )
        if not searched:
            return ModelResponse(parts=[ToolCallPart("search_open_library", {"title": "terraform"})])
        output = outputs[min(asked[0], len(outputs) - 1)]
        asked[0] += 1
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, output)])

    return FunctionModel(respond), asked


def _terraformers(reason: str = "A city is built on a moon.") -> dict[str, object]:
    return {"title": "The Terraformers", "author": "Annalee Newitz", "year": 2023, "reason": reason}


async def test_a_long_reply_is_sent_back_once_to_be_shortened():
    catalog = _Catalog([_terraform()])
    deps, _store = _deps(catalog)
    model, asked = _answers(
        {"reply": "x" * (MAX_HARNESS_REPLY_CHARS + 1), "books": [_terraformers()]},
        {"reply": "That's The Terraformers.", "books": [_terraformers()]},
    )
    result = await run_harness(request_with(member("terraform")), model, deps)
    assert asked[0] == 2
    assert result.reply == "That's The Terraformers."


async def test_a_long_reason_is_sent_back_once_to_be_shortened():
    catalog = _Catalog([_terraform()])
    deps, _store = _deps(catalog)
    model, asked = _answers(
        {"reply": "That's The Terraformers.", "books": [_terraformers("y" * (MAX_REASON_CHARS + 1))]},
        {"reply": "That's The Terraformers.", "books": [_terraformers()]},
    )
    result = await run_harness(request_with(member("terraform")), model, deps)
    assert asked[0] == 2
    assert result.books[0].reason == "A city is built on a moon."


async def test_a_reply_still_long_after_the_rewrite_is_shown():
    catalog = _Catalog([_terraform()])
    deps, _store = _deps(catalog)
    long_reply = "x" * (MAX_HARNESS_REPLY_CHARS + 1)
    model, asked = _answers({"reply": long_reply, "books": []})
    result = await run_harness(request_with(member("terraform")), model, deps)
    assert asked[0] == 2
    assert result.reply == long_reply


async def test_a_reply_naming_a_returned_book_with_no_card_is_sent_back():
    catalog = _Catalog([_terraform()])
    deps, _store = _deps(catalog)
    model, asked = _answers(
        {"reply": "I think it's The Terraformers by Annalee Newitz.", "books": []},
        {"reply": "I think it's The Terraformers by Annalee Newitz.", "books": [_terraformers()]},
    )
    result = await run_harness(request_with(member("terraform")), model, deps)
    assert asked[0] == 2
    assert [book.title for book in result.books] == ["The Terraformers"]


async def test_a_reply_that_says_a_book_is_shown_with_no_card_is_sent_back():
    catalog = _Catalog([_terraform()])
    deps, _store = _deps(catalog)
    model, asked = _answers(
        {"reply": "That settles it. The 1970 original is shown above.", "books": []},
        {"reply": "That's The Terraformers.", "books": [_terraformers()]},
    )
    result = await run_harness(request_with(member("terraform")), model, deps)
    assert asked[0] == 2
    assert [book.title for book in result.books] == ["The Terraformers"]


async def test_a_claim_still_unbacked_after_the_rewrite_is_removed():
    catalog = _Catalog([_terraform()])
    deps, _store = _deps(catalog)
    model, asked = _answers({"reply": "That settles it. The 1970 original is shown above.", "books": []})
    result = await run_harness(request_with(member("terraform")), model, deps)
    assert asked[0] == 2
    assert result.books == []
    assert result.reply == "That settles it."


def test_the_harness_instructions_ask_for_a_short_reply_to_the_member():
    text = HARNESS_INSTRUCTIONS.casefold()
    assert "speak to the member as you" in text
    assert "do not describe your searches" in text
    assert "a book the member turned down" in text
    reason = BookOption.model_fields["reason"].description or ""
    assert "why this book fits" in reason.casefold()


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


def test_the_instructions_ask_for_the_kind_of_book_not_only_a_title_word():
    text = HARNESS_INSTRUCTIONS.casefold()
    assert "a word in the title is not enough" in text
    assert "glass cozy fantasy novel" in text
    assert "say in one sentence why" in text


def _search_then_answer(output: dict[str, object], searches: int = 1):
    """Search the given number of times with a reason, then give the scripted answer."""

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        returns = [
            part
            for message in messages
            for part in message.parts
            if getattr(part, "part_kind", "") == "tool-return"
        ]
        if len(returns) >= searches:
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, output)])
        return ModelResponse(parts=[ToolCallPart(
            "search_open_library", {"title": "terraform", "why": "The member said terraform."}
        )])

    return FunctionModel(respond)


async def test_the_reason_the_records_and_each_choice_are_logged(monkeypatch):
    logged: list[tuple[str, dict[str, object]]] = []

    def info(message: str, **fields: object) -> None:
        logged.append((message, fields))

    monkeypatch.setattr("app.agent.logfire.info", info)
    deps, _store = _deps(_Catalog([_terraform()]))
    output = {
        "reply": "Here is one.",
        "books": [
            {"title": "The Terraformers", "author": "Annalee Newitz", "year": 2023, "reason": "Fits terraform."},
            {"title": "Blood Music", "author": "Greg Bear", "year": 1985, "reason": "Remembered."},
        ],
    }
    await run_harness(request_with(member("terraform")), _search_then_answer(output), deps)
    search = next(fields for message, fields in logged if message.startswith("Open Library search"))
    assert search["why"] == "The member said terraform."
    assert search["records"] == ["The Terraformers by Annalee Newitz (2023); subjects: Science fiction"]
    messages = [message for message, _fields in logged]
    assert "Model kept {title} by {author}" in messages
    dropped = [fields for message, fields in logged if message.startswith("Dropped")]
    assert dropped[0]["title"] == "Blood Music"


async def test_a_search_past_the_limit_tells_the_model_to_answer_from_what_it_has():
    catalog = _Catalog([_terraform()])
    deps, _store = _deps(catalog)
    output = {
        "reply": "Here is one.",
        "books": [{"title": "The Terraformers", "author": "Annalee Newitz", "year": 2023, "reason": "Fits."}],
    }
    result = await run_harness(
        request_with(member("terraform")), _search_then_answer(output, searches=2), deps, limit=1
    )
    assert catalog.calls == 1
    assert result.reply == "Here is one."
    assert [book.title for book in result.books] == ["The Terraformers"]


def _web_then_web(_messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    returns = [
        part for message in _messages for part in message.parts
        if getattr(part, "part_kind", "") == "tool-return"
    ]
    if len(returns) >= 2:
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"reply": "Tell me more.", "books": []})])
    return ModelResponse(parts=[ToolCallPart("search_web", {"query": "diamond body horror novel"})])


async def test_the_last_search_is_kept_for_open_library():
    deps, _store = _deps(_Catalog([]))
    web = _Web()
    deps.web = web
    await run_harness(request_with(member("diamond, body horror")), FunctionModel(_web_then_web), deps, limit=2)
    assert web.calls == 1
    assert deps.searches == 1


async def test_a_kept_book_whose_page_was_replaced_is_logged_as_kept(monkeypatch):
    logged: list[str] = []

    def info(message: str, **fields: object) -> None:
        logged.append(message)

    monkeypatch.setattr("app.agent.logfire.info", info)
    deps, _store = _deps(_Catalog([_terraform()]))
    output = {
        "reply": "Here is one.",
        "books": [{
            "title": "The Terraformers", "author": "Annalee Newitz", "year": 2023,
            "reason": "Fits.", "found_via": "example.com",
        }],
    }
    await run_harness(request_with(member("terraform")), _search_then_answer(output), deps)
    assert "Model kept {title} by {author}" in logged
    assert not any(message.startswith("Dropped {title} by {author}") for message in logged)


_STACK = "https://scifi.stackexchange.com/questions/263843"
_COLLIDER = "https://collider.com/best-fantasy-books-1990s-ranked/"


def _tower_pages() -> list[SearchHit]:
    return [
        SearchHit("Best 1990s fantasy, ranked", _COLLIDER, "Ranked lists.", "The fall of an empire in many 90s books."),
        SearchHit("Tiered magic", _STACK, "The question.", "This could be Garth Nix's The Seventh Tower series."),
    ]


def _the_fall(found_via: str | None) -> BookOption:
    return BookOption(title="The Fall", author="Garth Nix", year=2000, reason="r", found_via=found_via)


def test_a_page_that_does_not_name_the_book_is_never_linked():
    assert with_read_page(_the_fall("collider.com"), _tower_pages()).found_via == _STACK
    assert with_read_page(_the_fall(_COLLIDER), _tower_pages()[:1]).found_via is None


def test_the_page_the_model_gave_is_linked_when_it_names_the_book():
    assert with_read_page(_the_fall(_STACK), _tower_pages()).found_via == _STACK
    assert with_read_page(_the_fall("scifi.stackexchange.com"), _tower_pages()).found_via == _STACK


def test_a_book_with_no_page_links_the_first_page_that_names_it():
    assert with_read_page(_the_fall(None), _tower_pages()).found_via == _STACK


def test_an_invented_page_is_not_linked():
    page = "https://example.com/made-up"
    assert with_read_page(_the_fall(page), _tower_pages()[:1]).found_via is None



def test_the_instructions_say_what_to_do_with_genres_alone():
    text = HARNESS_INSTRUCTIONS.casefold()
    assert "on the suggest path the member wants ideas" in text
    assert "search the web for well-loved books" in text


def _seven_suns() -> CatalogHit:
    return CatalogHit("Hidden Empires", "Kevin J. Anderson", 2002, ("Science fiction",), None, None, None)


def _hidden_empire(reason: str = "The war with the hydrogues you remembered.") -> dict[str, object]:
    return {"title": "Hidden Empire", "author": "Kevin J. Anderson", "year": 2002, "reason": reason}


REMEMBERED_ORDER = "Thanks for catching that. A Darkness Forged in Fire is the first book in the series."


async def test_a_series_order_from_memory_is_sent_back_once():
    deps, _store = _deps(_Catalog([_seven_suns()]))
    model, asked = _answers(
        {"reply": REMEMBERED_ORDER, "books": [_hidden_empire()]},
        {"reply": "Thanks for catching that. Here is Hidden Empire.", "books": [_hidden_empire()]},
    )
    result = await run_harness(request_with(member("Darkness Forged in Fire is not part of the series")), model, deps)
    assert asked[0] == 2
    assert result.reply == "Thanks for catching that. Here is Hidden Empire."


async def test_a_series_order_still_unbacked_after_the_rewrite_is_removed():
    deps, _store = _deps(_Catalog([_seven_suns()]))
    model, asked = _answers(
        {"reply": REMEMBERED_ORDER, "books": [_hidden_empire("This is the second book in the saga. It has hydrogues.")]}
    )
    result = await run_harness(request_with(member("whats the 2nd book in the series")), model, deps)
    assert asked[0] == 2
    assert result.reply == "Thanks for catching that."
    assert result.books[0].reason == "It has hydrogues."


async def test_a_series_order_a_page_from_this_turn_states_is_kept():
    deps, _store = _deps(_Catalog([_seven_suns()]))
    deps.pages = [SearchHit("Seven Suns in order", "https://example.com/order", "Hidden Empire is book 1.")]
    reply = "Hidden Empire is the first book in the series."
    model, asked = _answers({"reply": reply, "books": [_hidden_empire()]})
    result = await run_harness(request_with(member("which comes first?")), model, deps)
    assert asked[0] == 1
    assert result.reply == reply


def test_the_instructions_keep_series_order_to_a_page_and_take_corrections():
    text = HARNESS_INSTRUCTIONS.casefold()
    assert "only when a web page from this turn says so" in text
    assert "your memory of a series is not a source" in text
    assert "believe them over your memory" in text


def _anthropic_reply(request: httpx2.Request) -> httpx2.Response:
    """Answer one Messages request in-process with a final_result tool call. Nothing leaves the test."""
    _sent.append(json.loads(request.content))
    return httpx2.Response(200, json={
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5.5",
        "content": [{
            "type": "tool_use",
            "id": "toolu_test",
            "name": "final_result",
            "input": {"reply": "Which book do you mean?", "books": []},
        }],
        "stop_reason": "tool_use",
        "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 5},
    })


_sent: list[dict[str, object]] = []


async def test_the_claude_route_builds_a_cached_request():
    """The real AnthropicModel maps the finder's messages and marks the cache points.

    The request goes to an in-process fake, so a mapping bug in the Anthropic SDK fails here.
    """
    _sent.clear()
    client = httpx2.AsyncClient(transport=httpx2.MockTransport(_anthropic_reply))
    model = AnthropicModel(
        "claude-haiku-5.5",
        provider=AnthropicProvider(base_url="http://gateway.test", api_key="test-token", http_client=client),
    )
    with override_allow_model_requests(True):
        answer = await run_harness(request_with(member("hi")), model, _deps(_Catalog([]))[0])
    assert answer.reply == "Which book do you mean?"
    body = _sent[0]
    assert body["cache_control"]["type"] == "ephemeral"
    assert body["system"][-1]["cache_control"]["type"] == "ephemeral"


async def test_each_tool_the_model_asked_for_and_what_ran_is_logged(monkeypatch):
    logged: list[tuple[str, dict[str, object]]] = []

    def info(message: str, **fields: object) -> None:
        logged.append((message, fields))

    monkeypatch.setattr("app.telemetry.logfire.info", info)
    deps, _store = _deps(_Catalog([_terraform()]))
    await run_harness(
        request_with(member("terraform")), _search_then_answer({"reply": "Kept.", "books": []}), deps
    )
    steps = [(message, fields) for message, fields in logged if message.startswith(("MODEL", "HARNESS"))]
    assert [(message, fields["tool"]) for message, fields in steps] == [
        ("MODEL ASKED : {tool} {detail}", "search_open_library"),
        ("HARNESS RAN : {tool} -> {detail}", "search_open_library"),
    ]
    assert "'title': 'terraform'" in str(steps[0][1]["detail"])
    assert str(steps[1][1]["detail"]).endswith("...")


async def test_the_tool_steps_are_logged_when_the_search_limit_stops_the_run(monkeypatch):
    logged: list[str] = []

    def info(message: str, **fields: object) -> None:
        logged.append(message)

    monkeypatch.setattr("app.telemetry.logfire.info", info)
    deps, _store = _deps(_Catalog([_terraform()]))
    output = {"reply": "Never sent.", "books": []}
    await run_harness(
        request_with(member("terraform")), _search_then_answer(output, searches=99), deps, limit=1
    )
    assert logged.count("MODEL ASKED : {tool} {detail}") >= 2
    assert "HARNESS RAN : {tool} -> {detail}" in logged


def _martian_turn(match: bool) -> FunctionModel:
    """Name The Martian after one search, and answer a title match call with match or no match."""
    output = {
        "reply": "That's The Martian.",
        "books": [{"title": "The Martian", "author": "Andy Weir", "year": 2011, "reason": "Stranded on Mars."}],
    }

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        tool = info.output_tools[0]
        if "match" in tool.parameters_json_schema.get("properties", {}):
            return ModelResponse(parts=[ToolCallPart(tool.name, {"match": match})])
        for message in messages:
            if any(getattr(part, "part_kind", "") == "tool-return" for part in message.parts):
                return ModelResponse(parts=[ToolCallPart(tool.name, output)])
        return ModelResponse(parts=[ToolCallPart("search_open_library", {"title": "The Martian"})])

    return FunctionModel(respond)


def _chronicles() -> CatalogHit:
    return CatalogHit("The Martian Chronicles", "Andy Weir", None, (), None, None, None)


async def test_by_default_the_rule_keeps_a_longer_title(monkeypatch):
    monkeypatch.delenv("TITLE_MATCH", raising=False)
    deps, _store = _deps(_Catalog([_chronicles()]))
    result = await run_harness(request_with(member("stranded on mars")), _martian_turn(False), deps)
    assert [book.title for book in result.books] == ["The Martian"]


async def test_with_title_match_model_the_model_no_match_drops_the_book(monkeypatch):
    monkeypatch.setenv("TITLE_MATCH", "model")
    deps, _store = _deps(_Catalog([_chronicles()]))
    result = await run_harness(request_with(member("stranded on mars")), _martian_turn(False), deps)
    assert result.books == []
    assert deps.title_matches == {("The Martian", "The Martian Chronicles"): False}
