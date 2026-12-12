import asyncio
from collections.abc import Iterator

import pytest
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import override_allow_model_requests
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app import title_match
from app.agent import BookOption
from app.rules.catalog import CatalogHit, title_match_mode
from app.title_match import MATCH_INSTRUCTIONS, model_pairs, titles_match

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def no_real_model() -> Iterator[None]:
    with override_allow_model_requests(False):
        yield


def _says(match: bool, calls: list[int] | None = None) -> FunctionModel:
    def answer(_messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if calls is not None:
            calls.append(1)
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"match": match})])

    return FunctionModel(answer)


def _fails() -> FunctionModel:
    def fail(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        raise UnexpectedModelBehavior("match call failed")

    return FunctionModel(fail)


def _hit(title: str, author: str = "Andy Weir") -> CatalogHit:
    return CatalogHit(title, author, None, (), None, None, None)


def _book(title: str, author: str = "Andy Weir") -> BookOption:
    return BookOption(title=title, author=author, year=None, reason="r")


def test_the_rule_decides_unless_title_match_says_model(monkeypatch):
    monkeypatch.delenv("TITLE_MATCH", raising=False)
    assert title_match_mode() == "rule"
    monkeypatch.setenv("TITLE_MATCH", "rule")
    assert title_match_mode() == "rule"
    monkeypatch.setenv("TITLE_MATCH", "nonsense")
    assert title_match_mode() == "rule"
    monkeypatch.setenv("TITLE_MATCH", " Model ")
    assert title_match_mode() == "model"


def test_the_instructions_say_a_longer_title_is_a_different_book():
    assert "The Martian and The Martian Chronicles do not match" in MATCH_INSTRUCTIONS


async def test_the_model_no_match_leaves_out_a_longer_title():
    pairs = await model_pairs([_book("The Martian")], [_hit("The Martian Chronicles")], _says(False), {})
    assert pairs == []


async def test_the_model_match_keeps_a_record_and_pairs_it_with_the_book():
    book = _book("Dead Wake: The Last Crossing of the Lusitania", "Erik Larson")
    hit = _hit("Dead Wake", "Erik Larson")
    assert await model_pairs([book], [hit], _says(True), {}) == [(book, hit)]


async def test_the_author_is_still_checked_by_the_rule():
    calls: list[int] = []
    pairs = await model_pairs([_book("Hidden Empire", "Kevin J. Anderson")], [_hit("Hidden Empires", "Someone Else")], _says(True, calls), {})
    assert pairs == []
    assert calls == []


async def test_the_same_title_matches_without_asking():
    calls: list[int] = []
    assert await titles_match("the  martian", "The Martian", _says(False, calls), {}) is True
    assert calls == []


async def test_a_pair_is_asked_once_per_turn():
    calls: list[int] = []
    cache: dict[tuple[str, str], bool] = {}
    model = _says(True, calls)
    await titles_match("Hidden Empire", "Hidden Empires", model, cache)
    await titles_match("Hidden Empire", "Hidden Empires", model, cache)
    assert calls == [1]


async def test_a_failed_call_uses_the_rule():
    model = _fails()
    assert await titles_match("Dead Wake", "Dead Wake: The Last Crossing", model, {}) is True
    assert await titles_match("Blood Music", "The Martian", model, {}) is False


async def test_a_slow_call_uses_the_rule(monkeypatch):
    monkeypatch.setattr(title_match, "MATCH_TIMEOUT_SECONDS", 0.01)

    async def slow(_messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        await asyncio.sleep(1)
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"match": False})])

    assert await titles_match("The Martian", "The Martian Chronicles", FunctionModel(slow), {}) is True


async def test_at_most_three_books_are_kept():
    books = [_book(f"Book number {n}") for n in range(5)]
    hits = [_hit(f"Book number {n}") for n in range(5)]
    pairs = await model_pairs(books, hits, _says(False), {})
    assert [hit.title for _book, hit in pairs] == ["Book number 0", "Book number 1", "Book number 2"]
