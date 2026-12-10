"""The summary call, once per book Open Library confirmed."""

from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic_ai import Agent
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.models import Model

from app.rules.catalog import MAX_SUMMARY_CHARS, description_is_usable, shown_summary

SummarySource = Literal["open_library", "model", "member"]


class JacketSummary(BaseModel):
    """The jacket summary, in the model's own words."""

    model_config = ConfigDict(extra="forbid")

    summary: str
    gives_away_the_ending: bool = False


SUMMARY_INSTRUCTIONS = (
    "Write a jacket summary in your own words. "
    "Write only about the book. Do not say that details are missing, and do not mention the summary. "
    "Stay under 500 characters and end on a complete sentence. "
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

REWRITE = (
    "That summary is longer than 500 characters. "
    "Write it again in at most 500 characters, and end on a complete sentence."
)

ANOTHER = (
    "The member asked for a different summary. "
    "Write a new one with different wording, under the same rules. "
    "Use only the Open Library description. "
    "Do not add plot, characters, or events that it does not mention."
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
    A summary longer than 500 characters is sent back to be written again.
    If that rewrite is still too long, it is shown as written.
    A failed call leaves the summary empty and does not fail the request.
    """
    source: SummarySource = "open_library" if description_is_usable(description) else "model"
    note = "usable" if source == "open_library" else "not usable"
    prompt = (
        f"Title: {title}\nAuthor: {author}\nMember: {member_text}\n"
        f"Open Library description ({note}): {description or '(none)'}"
    )
    return await _written(prompt, source, model)


class NoDescription(Exception):
    """The book has no usable Open Library description to write a new summary from."""


async def write_new_summary(
    title: str,
    author: str,
    description: str | None,
    previous: str,
    model: Model,
) -> tuple[str, SummarySource]:
    """Return a fresh summary for the Add to shelf form, and where it came from.

    It follows the same rules as `write_summary`, and the prompt also carries
    the summary the member did not want, so the new one is worded differently.
    It is written only from a usable Open Library description, so it never
    makes up a plot from what the model thinks it knows; without one it raises
    `NoDescription` and the model is not called.
    There is no member text, because the form does not keep the chat.
    """
    if not description_is_usable(description):
        raise NoDescription
    prompt = (
        f"Title: {title}\nAuthor: {author}\n"
        f"Open Library description (usable): {description}\n\n"
        f"{ANOTHER}\nSummary to replace: {previous.strip() or '(none)'}"
    )
    return await _written(prompt, "open_library", model)


async def _written(prompt: str, source: SummarySource, model: Model) -> tuple[str, SummarySource]:
    """Draft a summary, rewrite it once when too long, and apply the shown rules."""
    first = await _draft(prompt, model)
    if first is None:
        return "", "member"
    chosen = first
    if len(first.summary) > MAX_SUMMARY_CHARS:
        second = await _draft(f"{prompt}\n\n{REWRITE}", model)
        if second is not None and second.summary.strip():
            chosen = second
    text = shown_summary(chosen.summary, chosen.gives_away_the_ending)
    if not text:
        return "", "member"
    return text, source


async def _draft(prompt: str, model: Model) -> JacketSummary | None:
    """Return one summary draft, or nothing when the call fails."""
    try:
        result = await summary_agent.run(prompt, model=model)
    except AgentRunError:
        return None
    return result.output
