from collections.abc import Iterator

import pytest
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.models import override_allow_model_requests
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

from app.summary import write_summary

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


async def test_a_summary_longer_than_500_characters_is_cut_to_500():
    long = "A crew is sent toward a signal. " * 30
    summary, source = await write_summary(
        "Blindsight",
        "Peter Watts",
        "first contact",
        USABLE,
        TestModel(custom_output_args={"summary": long}),
    )
    assert len(summary) == 500
    assert summary == long[:500]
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
