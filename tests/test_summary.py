from collections.abc import Iterator

import pytest
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import override_allow_model_requests
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

from app.summary import NoDescription, write_new_summary, write_summary

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def no_real_model() -> Iterator[None]:
    with override_allow_model_requests(False):
        yield


USABLE = "A scientist injects himself with intelligent cells, and they remake him completely."


async def test_a_usable_description_is_marked_open_library():
    summary, source = await write_summary(
        "Blood Music",
        "Greg Bear",
        "biology",
        USABLE,
        TestModel(custom_output_args={"summary": "Cells remake a man."}),
    )
    assert summary == "Cells remake a man."
    assert source == "open_library"


async def test_an_empty_summary_is_left_for_the_member():
    summary, source = await write_summary(
        "Unknown",
        "Nobody",
        "a book",
        None,
        TestModel(custom_output_args={"summary": "  "}),
    )
    assert summary == ""
    assert source == "member"


async def test_a_summary_of_500_characters_is_kept():
    text = "A" * 500
    summary, source = await write_summary(
        "Blindsight",
        "Peter Watts",
        "first contact",
        USABLE,
        TestModel(custom_output_args={"summary": text}),
    )
    assert summary == text
    assert source == "open_library"


async def test_a_summary_over_500_characters_is_rewritten_shorter():
    short = "A crew answers a signal from beyond Neptune."

    def shorten(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        asked = " ".join(
            part.content
            for message in messages
            for part in message.parts
            if isinstance(getattr(part, "content", None), str)
        )
        text = short if "Write it again" in asked else "word " * 200
        return ModelResponse(parts=[ToolCallPart(tool_name=info.output_tools[0].name, args={"summary": text})])

    summary, source = await write_summary(
        "Blindsight",
        "Peter Watts",
        "first contact",
        USABLE,
        FunctionModel(shorten),
    )
    assert summary == short
    assert source == "open_library"


async def test_a_summary_that_stays_over_500_characters_is_shown():
    written = "x" * 501
    summary, source = await write_summary(
        "Blindsight",
        "Peter Watts",
        "first contact",
        USABLE,
        TestModel(custom_output_args={"summary": written}),
    )
    assert summary == written
    assert source == "open_library"


async def test_a_summary_that_gives_away_the_ending_is_left_empty():
    summary, source = await write_summary(
        "Murder on the Orient Express",
        "Agatha Christie",
        "a train",
        USABLE,
        TestModel(
            custom_output_args={
                "summary": "Every passenger took part, and the doctor is the culprit.",
                "gives_away_the_ending": True,
            }
        ),
    )
    assert summary == ""
    assert source == "member"


async def test_a_failed_summary_call_leaves_the_summary_empty():
    def fail(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        raise UnexpectedModelBehavior("summary failed")

    summary, source = await write_summary(
        "Contact",
        "Carl Sagan",
        "aliens",
        USABLE,
        FunctionModel(fail),
    )
    assert summary == ""
    assert source == "member"


async def test_the_death_of_a_planet_stays_on_the_jacket():
    summary, source = await write_summary(
        "Childhood's End",
        "Arthur C. Clarke",
        "aliens",
        USABLE,
        TestModel(custom_output_args={"summary": "The death of a planet starts the story."}),
    )
    assert summary == "The death of a planet starts the story."
    assert source == "open_library"


async def test_an_unusable_description_is_marked_as_the_model():
    _summary, source = await write_summary(
        "Blood Music",
        "Greg Bear",
        "biology",
        "trop court",
        TestModel(custom_output_args={"summary": "What the model knew."}),
    )
    assert source == "model"


def _asked(messages: list[ModelMessage]) -> str:
    return " ".join(
        part.content
        for message in messages
        for part in message.parts
        if isinstance(getattr(part, "content", None), str)
    )


async def test_a_new_summary_is_grounded_in_the_description_and_replaces_the_old_one():
    seen: list[str] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen.append(_asked(messages))
        return ModelResponse(
            parts=[ToolCallPart(tool_name=info.output_tools[0].name, args={"summary": "A man's cells awaken."})]
        )

    summary, source = await write_new_summary(
        "Blood Music", "Greg Bear", USABLE, "Cells remake a man.", FunctionModel(answer)
    )
    assert summary == "A man's cells awaken."
    assert source == "open_library"
    assert USABLE in seen[0]
    assert "(usable)" in seen[0]
    assert "Summary to replace: Cells remake a man." in seen[0]
    assert "Do not add plot" in seen[0]


async def test_a_new_summary_needs_a_usable_description_and_never_calls_the_model():
    def never(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        raise AssertionError("the model was called")

    for description in (None, "", "Too short."):
        with pytest.raises(NoDescription):
            await write_new_summary("Hidden Empire", "Kevin J. Anderson", description, "", FunctionModel(never))


async def test_a_new_summary_that_gives_away_the_ending_is_empty():
    summary, source = await write_new_summary(
        "Murder on the Orient Express",
        "Agatha Christie",
        USABLE,
        "A murder on a train.",
        TestModel(custom_output_args={"summary": "They all did it.", "gives_away_the_ending": True}),
    )
    assert (summary, source) == ("", "member")


async def test_a_failed_new_summary_call_is_empty():
    def fail(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        raise UnexpectedModelBehavior("summary failed")

    summary, source = await write_new_summary("Contact", "Carl Sagan", USABLE, "Old.", FunctionModel(fail))
    assert (summary, source) == ("", "member")
