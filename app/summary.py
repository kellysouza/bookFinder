"""The summary call, once per book Open Library confirmed."""

from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field
from pydantic_ai import Agent
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.models import Model

from app.rules.catalog import description_is_usable, shown_summary, truncate_summary

SummarySource = Literal["open_library", "model", "member"]


class JacketSummary(BaseModel):
    """The jacket summary, in the model's own words."""

    model_config = ConfigDict(extra="forbid")

    summary: Annotated[str, BeforeValidator(truncate_summary)] = Field(max_length=500)
    gives_away_the_ending: bool = False


SUMMARY_INSTRUCTIONS = (
    "Write a jacket summary in your own words. "
    "Do not copy the Open Library description. "
    "Set gives_away_the_ending to true when the summary reveals the ending, the twist, or the culprit. "
    "A death that is only the premise is not that. "
    "When the note says the description is usable, base the summary on it. "
    "When the note says it is not usable, use what you already know. "
    "If you do not know the book, return an empty summary."
)

summary_agent: Agent[None, JacketSummary] = Agent(
    output_type=JacketSummary,
    instructions=SUMMARY_INSTRUCTIONS,
)


async def write_summary(
    title: str,
    author: str,
    member_text: str,
    description: str | None,
    model: Model,
) -> tuple[str, SummarySource]:
    """Return the summary and where it came from.

    A usable Open Library description is rewritten and marked open_library.
    Otherwise the model may use what it knows, marked model.
    An empty summary is left for the member to write.
    A summary that reveals the ending, the twist, or the culprit is left empty too.
    A failed summary call leaves that summary empty and does not fail the request.
    """
    source: SummarySource = "open_library" if description_is_usable(description) else "model"
    note = "usable" if source == "open_library" else "not usable"
    prompt = (
        f"Title: {title}\nAuthor: {author}\nMember: {member_text}\n"
        f"Open Library description ({note}): {description or '(none)'}"
    )
    try:
        result = await summary_agent.run(prompt, model=model)
    except AgentRunError:
        return "", "member"
    text = shown_summary(result.output.summary, result.output.gives_away_the_ending)
    if not text:
        return "", "member"
    return text, source
