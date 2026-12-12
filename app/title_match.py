"""The model's match or no match between a title it named and an Open Library record title."""

import asyncio
from collections.abc import Sequence

import logfire
from pydantic import BaseModel, ConfigDict
from pydantic_ai import Agent
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.models import Model

from app.rules.books import NamedBook
from app.rules.catalog import CatalogHit, authors_match, rule_titles_match, same_titles
from app.rules.conversation import MAX_BOOKS

MATCH_TIMEOUT_SECONDS = 10.0

MatchCache = dict[tuple[str, str], bool]


class TitleMatch(BaseModel):
    """Whether the two titles name the same book."""

    model_config = ConfigDict(extra="forbid")

    match: bool


MATCH_INSTRUCTIONS = (
    "You get a book title someone named and the title of a library record. "
    "Set match to true only when both name the same book. "
    "Case, punctuation, a leading article, or a subtitle added to one of them does not make them different. "
    "A different book whose title starts with the same words is not a match, "
    "so The Martian and The Martian Chronicles do not match. "
    "Another book in the same series is not a match."
)

title_match_agent: Agent[None, TitleMatch] = Agent(output_type=TitleMatch, instructions=MATCH_INSTRUCTIONS)


async def model_pairs[Book: NamedBook](
    books: Sequence[Book], hits: Sequence[CatalogHit], model: Model, cache: MatchCache
) -> list[tuple[Book, CatalogHit]]:
    """Return each book paired with the first hit the model says it names, in the model's order.

    The author is still checked by the rule; only the title is the model's decision. At most three are kept.
    """
    pairs: list[tuple[Book, CatalogHit]] = []
    for book in books:
        if len(pairs) == MAX_BOOKS:
            break
        candidates = [hit for hit in hits if authors_match(book.author, hit.author)]
        answers = await asyncio.gather(*[
            titles_match(book.title, hit.title, model, cache) for hit in candidates
        ])
        hit = next((hit for hit, said in zip(candidates, answers, strict=True) if said), None)
        if hit is not None:
            pairs.append((book, hit))
    return pairs


async def titles_match(title: str, record_title: str, model: Model, cache: MatchCache) -> bool:
    """Return the model's match or no match, asked once per pair of titles.

    Titles that are the same aside from case and spacing match without asking.
    A failed call, or one slower than ten seconds, uses the rule's answer, so the turn still runs.
    """
    if same_titles(title, record_title):
        return True
    key = (title, record_title)
    if key not in cache:
        cache[key] = await _asked(title, record_title, model)
    return cache[key]


async def _asked(title: str, record_title: str, model: Model) -> bool:
    prompt = f"Title named: {title}\nRecord title: {record_title}"
    try:
        result = await asyncio.wait_for(title_match_agent.run(prompt, model=model), MATCH_TIMEOUT_SECONDS)
    except (AgentRunError, TimeoutError) as error:
        fallback = rule_titles_match(title, record_title)
        logfire.warn(
            "Title match call failed for {title} / {record}; rule says {fallback}: {error}",
            title=title,
            record=record_title,
            fallback=fallback,
            error=str(error),
        )
        return fallback
    said = result.output.match
    logfire.info("Model title match {title} / {record}: {said}", title=title, record=record_title, said=said)
    return said
