import asyncio
from collections.abc import Iterator

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models import override_allow_model_requests
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

from app import readback
from app.readback import friendly_phrase
from app.rules.readback import MAX_PHRASE_CHARS, clean_phrase

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def no_real_model() -> Iterator[None]:
    with override_allow_model_requests(False):
        yield


async def test_the_query_comes_back_in_friendly_words():
    model = TestModel(custom_output_args={"phrase": "a book where the main character says amaze amaze amaze"})
    phrase = await friendly_phrase('"amaze amaze amaze" main character says book novel', model)
    assert phrase == "a book where the main character says amaze amaze amaze"


async def test_a_failed_call_says_nothing():
    def broken(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=[TextPart("I will not use the output tool.")])

    assert await friendly_phrase("heartwarming post-apocalyptic novels", FunctionModel(broken)) == ""


async def test_a_slow_call_says_nothing(monkeypatch: pytest.MonkeyPatch):
    async def slow(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        await asyncio.sleep(1)
        raise AssertionError("not reached")

    monkeypatch.setattr(readback, "READBACK_SECONDS", 0.01)
    assert await friendly_phrase("heartwarming post-apocalyptic novels", FunctionModel(slow)) == ""


def test_quotes_and_end_punctuation_are_dropped_but_apostrophes_stay():
    assert clean_phrase(' "books like Pratchett\'s Discworld"! ') == "books like Pratchett's Discworld"
    assert clean_phrase("'a book about a ship that sinks.'") == "a book about a ship that sinks"


def test_a_phrase_too_long_to_say_is_dropped():
    assert clean_phrase("a " * MAX_PHRASE_CHARS) == ""
