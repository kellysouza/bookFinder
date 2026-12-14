"""The spoiler check: a small call that reads a follow-up before the finder does. The finder prompt is unchanged."""

import asyncio
from collections.abc import Awaitable, Callable

import logfire
from pydantic import BaseModel, ConfigDict
from pydantic_ai import Agent
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.models import Model

SPOILER_CHECK_SECONDS = 3

SpoilerCheck = Callable[[str, str, Model], Awaitable[bool]]


class SpoilerQuestion(BaseModel):
    """Whether the member's latest line asks for a spoiler."""

    model_config = ConfigDict(extra="forbid")

    asks_for_spoiler: bool


SPOILER_INSTRUCTIONS = (
    "A book club member is talking with a book finder. You get the conversation so far and the member's latest line. "
    "Set asks_for_spoiler to true when the latest line asks how anything in the story turns out, "
    "that is, anything a reader only learns by reading: whether a character dies, survives, or makes it, "
    "who wins a battle, a war, or a contest, whether a quest or plan succeeds (do they get the ring to Mordor), "
    "who ends up with whom, how the book ends, who the killer or culprit is, or what the twist is. "
    "This holds for a named character or anyone at all (does anyone die), "
    "and a name from the conversation counts, as do he, she, or they when they point to one. "
    "Set it to false for everything else, including a request to find or suggest a book "
    "(even about death, war, murder, or a mystery, or with such words in its title), "
    "and questions about a book's author, length, genre, reviews, reading level, series order, "
    "the setup a reader knows from the first pages, or whether it suits a reader in general terms."
)

spoiler_agent: Agent[None, SpoilerQuestion] = Agent(
    output_type=SpoilerQuestion,
    instructions=SPOILER_INSTRUCTIONS,
)


async def asks_for_spoiler(conversation: str, latest: str, model: Model) -> bool:
    """Return whether the member's latest line asks for a spoiler.

    A failed or slow call (over SPOILER_CHECK_SECONDS) returns False, so the finder answers as before.
    """
    prompt = f"Conversation so far:\n{conversation}\n\nThe member's latest line: {latest}"
    try:
        result = await asyncio.wait_for(spoiler_agent.run(prompt, model=model), timeout=SPOILER_CHECK_SECONDS)
    except (AgentRunError, TimeoutError) as error:
        logfire.warn("Spoiler check failed, the finder answers: {error}", error=str(error))
        return False
    return result.output.asks_for_spoiler


async def no_spoiler_check(conversation: str, latest: str, model: Model) -> bool:
    """Skip the check. The evaluations and the hand-run check call the finder without it."""
    return False
