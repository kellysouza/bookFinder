"""The read-back call: the guide's first search, said back in friendly words. The search itself is unchanged."""

import asyncio

from pydantic import BaseModel, ConfigDict
from pydantic_ai import Agent
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.models import Model

from app.rules.readback import clean_phrase

READBACK_SECONDS = 5


class FriendlyPhrase(BaseModel):
    """What the member is looking for, as the guide would say it."""

    model_config = ConfigDict(extra="forbid")

    phrase: str


READBACK_INSTRUCTIONS = (
    "You get a web search query that a book finder wrote for a member. "
    "Say what the member is looking for as a short, friendly phrase that fits after 'Oh, ' "
    "in a sentence a librarian says aloud. "
    "Start with 'a book' or 'books', stay under 14 words, and use no quotation marks. "
    "Leave out search words such as novel, list, best, recommended, reviews, and site names. "
    "Keep a quoted line from the book as words in the phrase. "
    "Example: the query '\"amaze amaze amaze\" main character says book novel' becomes "
    "'a book where the main character says amaze amaze amaze'."
)

readback_agent: Agent[None, FriendlyPhrase] = Agent(
    output_type=FriendlyPhrase,
    instructions=READBACK_INSTRUCTIONS,
)


async def friendly_phrase(query: str, model: Model) -> str:
    """Return the query as a phrase the guide can say, or an empty string.

    A failed or slow call (over READBACK_SECONDS) returns an empty string, and the guide says nothing.
    """
    try:
        result = await asyncio.wait_for(
            readback_agent.run(f"Query: {query}", model=model), timeout=READBACK_SECONDS
        )
    except (AgentRunError, TimeoutError):
        return ""
    return clean_phrase(result.output.phrase)
