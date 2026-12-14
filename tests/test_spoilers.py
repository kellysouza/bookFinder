import asyncio

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models import override_allow_model_requests
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

from app import spoilers
from app.rules.spoilers import (
    NO_SPOILERS,
    NO_SPOILERS_DEFAULT,
    is_checked_for_spoilers,
    no_spoilers_line,
)


@pytest.fixture(autouse=True)
def no_real_model():
    with override_allow_model_requests(False):
        yield


@pytest.mark.parametrize("answer", [True, False])
def test_the_check_returns_the_model_answer(answer):
    model = TestModel(custom_output_args={"asks_for_spoiler": answer})
    assert asyncio.run(spoilers.asks_for_spoiler("member: amaze", "Does Rocky die?", model)) is answer


def test_a_failed_check_lets_the_finder_answer():
    def broken(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=[TextPart("not the output tool")])

    assert asyncio.run(spoilers.asks_for_spoiler("", "Does Rocky die?", FunctionModel(broken))) is False


def test_a_slow_check_lets_the_finder_answer(monkeypatch):
    async def slow(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        await asyncio.sleep(1)
        raise AssertionError("should have timed out")

    monkeypatch.setattr(spoilers, "SPOILER_CHECK_SECONDS", 0.01)
    model = FunctionModel(stream_function=None, function=slow)
    assert asyncio.run(spoilers.asks_for_spoiler("", "Does Rocky die?", model)) is False


def test_only_a_follow_up_is_checked():
    assert not is_checked_for_spoilers(1)
    assert is_checked_for_spoilers(2)


def test_each_guide_has_its_own_line():
    assert no_spoilers_line("wizard") == NO_SPOILERS["wizard"]
    assert no_spoilers_line("librarian") == "Oh, I can't tell you that, dear! You'll have to read it and find out."
    assert no_spoilers_line(None) == NO_SPOILERS_DEFAULT
