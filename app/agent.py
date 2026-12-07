"""The finder agent, the request it answers, and the answer it gives."""

import asyncio
import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal, Protocol, Self

import logfire
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.models import Model
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.usage import UsageLimits

from app.openlibrary import CatalogUnavailable
from app.rules.catalog import CatalogHit, kept_hits, reply_for_cards
from app.rules.conversation import (
    MAX_BOOKS,
    MAX_FINDER_REPLY_CHARS,
    MAX_HARNESS_REPLY_CHARS,
    MAX_MEMBER_LINE_CHARS,
    MAX_MEMBER_LINES,
    MAX_REASON_CHARS,
    search_step_limit,
)
from app.rules.progress import searching_for
from app.rules.web import SearchHit
from app.websearch import SearchUnavailable

FinderPath = Literal["find", "suggest"]


class Turn(BaseModel):
    """One line of the conversation, from the member or the finder."""

    model_config = ConfigDict(extra="forbid")

    speaker: Literal["member", "finder"]
    text: str

    @model_validator(mode="after")
    def check_text(self) -> Self:
        """Reject a blank line, or one longer than the speaker's limit."""
        if not self.text.strip():
            raise ValueError("a line cannot be blank")
        limit = MAX_MEMBER_LINE_CHARS if self.speaker == "member" else MAX_FINDER_REPLY_CHARS
        if len(self.text) > limit:
            raise ValueError(f"a {self.speaker} line is at most {limit} characters")
        return self


class BookOption(BaseModel):
    """One book the finder can show."""

    model_config = ConfigDict(extra="forbid")

    title: str
    author: str
    year: int | None
    reason: str = Field(
        description="One sentence to the member on why this book fits what they asked for."
        " No notes about searches, records, or tags."
    )


class FinderRequest(BaseModel):
    """The chosen path, the conversation so far, and the books shown now."""

    model_config = ConfigDict(extra="forbid")

    path: FinderPath
    turns: list[Turn]
    books: list[BookOption] = Field(default=[], max_length=MAX_BOOKS)
    session_id: int | None = None

    @model_validator(mode="after")
    def check_turns(self) -> Self:
        """Require the last turn to be the member's, within the line limit."""
        if not self.turns or self.turns[-1].speaker != "member":
            raise ValueError("the last turn must be the member's")
        member_lines = sum(1 for turn in self.turns if turn.speaker == "member")
        if member_lines > MAX_MEMBER_LINES:
            raise ValueError(f"a conversation has at most {MAX_MEMBER_LINES} member lines")
        return self


class FinderAnswer(BaseModel):
    """The reply and the current list of likely books."""

    model_config = ConfigDict(extra="forbid")

    reply: str = Field(max_length=MAX_FINDER_REPLY_CHARS)
    books: list[BookOption] = Field(max_length=MAX_BOOKS)


def gateway_model(name: str = "claude-haiku-5.5") -> OpenAIChatModel:
    """Return a course gateway model, reading its settings from the environment."""
    load_dotenv()
    provider = OpenAIProvider(
        base_url=os.environ["LLM_API_GATEWAY"],
        api_key=os.environ["LLM_API_TOKEN"],
    )
    return OpenAIChatModel(name, provider=provider)


def _book_line(book: BookOption) -> str:
    """Return one book as a prompt line: title, author, and year when known."""
    parts = [book.title, book.author]
    if book.year is not None:
        parts.append(str(book.year))
    return "- " + ", ".join(parts)


def prompt_for(request: FinderRequest) -> str:
    """Return the path, the books shown now, and the conversation, as plain text."""
    lines = [f"Path: {request.path}", "Books shown now:"]
    lines += [_book_line(book) for book in request.books] or ["(none)"]
    lines.append("Conversation, oldest first:")
    lines += [f"{turn.speaker.capitalize()}: {turn.text}" for turn in request.turns]
    return "\n".join(lines)


class SearchCatalog(Protocol):
    """The field search the harness calls. Open Library is the production catalog."""

    def search_fields(
        self,
        *,
        title: str | None = None,
        author: str | None = None,
        subject: str | None = None,
    ) -> list[CatalogHit]:
        """Return hits for the fields the model sent."""


class SearchWeb(Protocol):
    """The web search the harness calls."""

    def search(self, query: str) -> list[SearchHit]:
        """Return hits for this phrase."""


class SearchLog(Protocol):
    """Stores one row per search."""

    def remember_search(self, session_id: int, words: str, outcome: str) -> None:
        """Store the words sent and how the call ended."""


Progress = Callable[[str], Awaitable[None]]

HARNESS_INSTRUCTIONS = (
    "The member is nominating a book for their book club. People nominate every kind of book. "
    "You have two tools: search Open Library by title, author, subject, or any mix, "
    "and search the web by a phrase. "
    "You choose which tool to call, and you may call either one again. "
    "The web search is for a thin clue: a word from the title, a subject, or a description, "
    "and not yet a full title and author. Put the title word in the phrase. "
    "Use the pages to learn the real title and author. "
    "Open Library is the lookup once you know a title, an author, or both. "
    "Send a subject only with a title or an author. "
    "Do not name a book whose title lacks a word the member said is in the name. "
    "Use whichever fields the member gave. Search again when a result gives you a better title or author. "
    "Leave out a returned book the member's own clue rules out. More than one kept book is fine. "
    "Look a title up in Open Library before you name it, including one you only saw on the web. "
    "The books shown now are already on the page. Find different ones. "
    "Name at most three books. Use at most the number of searches you are given. "
    "When the searches run out, answer from the records you already have. "
    "Name only a book that will be on a card. Do not mention a book you left out "
    "or a book the member turned down. "
    "Do not invent a subject the member did not give. Do not name a book a tool did not return. "
    "Never reveal endings, twists, culprits, or deaths. "
    f"Speak to the member as you, in two or three short sentences, under {MAX_HARNESS_REPLY_CHARS} characters. "
    "Do not describe your searches, the tools, Open Library, subject tags, or what you could not confirm."
)


@dataclass
class SearchDeps:
    """The catalog, the web, and the hits gathered on this turn."""

    catalog: SearchCatalog
    web: SearchWeb
    store: SearchLog
    session_id: int
    hits: list[CatalogHit]
    report: Progress
    limit: int = 5


def _within_budget(ctx: RunContext[SearchDeps], tool_def: ToolDefinition) -> ToolDefinition | None:
    """Hide the search tools once this turn has used its searches, so the model can answer."""
    if ctx.usage.tool_calls >= ctx.deps.limit:
        return None
    return tool_def


harness_agent: Agent[SearchDeps, FinderAnswer] = Agent(
    deps_type=SearchDeps,
    output_type=FinderAnswer,
    instructions=HARNESS_INSTRUCTIONS,
    model_settings=ModelSettings(parallel_tool_calls=False),
)


@harness_agent.output_validator
def check_harness_reply(ctx: RunContext[SearchDeps], output: FinderAnswer) -> FinderAnswer:
    """Ask again when a card has no reply, or once when the reply or a reason is too long.

    A blank line would lock the next turn. A reply still too long after one rewrite is shown.
    """
    if output.books and not output.reply.strip():
        raise ModelRetry("Write a reply to the member.")
    if ctx.retry == 0 and _too_long(output):
        raise ModelRetry(
            f"Keep the reply under {MAX_HARNESS_REPLY_CHARS} characters"
            f" and each reason under {MAX_REASON_CHARS} characters."
        )
    return output


def _too_long(output: FinderAnswer) -> bool:
    """Return whether the reply or any reason is over its limit."""
    if len(output.reply) > MAX_HARNESS_REPLY_CHARS:
        return True
    return any(len(book.reason) > MAX_REASON_CHARS for book in output.books)


def _given(*parts: str | None) -> str:
    """Return the non-empty parts as one line."""
    return " ".join(part.strip() for part in parts if part and part.strip())


def _hit_rows(hits: list[CatalogHit]) -> list[dict[str, object]]:
    """Return the fields the model uses to judge a hit."""
    return [
        {"title": hit.title, "author": hit.author, "year": hit.year, "subjects": list(hit.subjects)}
        for hit in hits
    ]


def _remember(deps: SearchDeps, words: str, outcome: str) -> None:
    """Store this search."""
    deps.store.remember_search(deps.session_id, words, outcome)


@harness_agent.tool(prepare=_within_budget)
async def search_open_library(
    ctx: RunContext[SearchDeps],
    title: str | None = None,
    author: str | None = None,
    subject: str | None = None,
) -> list[dict[str, object]] | dict[str, str]:
    """Look up a book once you know its title, its author, or both.

    Send a subject only together with a title or an author. A returned record can become a card.
    """
    deps = ctx.deps
    words = _given(title, author, subject)
    if not words:
        return []
    await deps.report(searching_for(words))
    try:
        hits = await asyncio.to_thread(
            deps.catalog.search_fields, title=title, author=author, subject=subject
        )
    except CatalogUnavailable as error:
        _remember(deps, words, error.outcome)
        _log_catalog(title, author, subject, "")
        return {"error": error.outcome}
    deps.hits.extend(hits)
    outcome = "books came back" if hits else "nothing matched"
    _remember(deps, words, outcome)
    _log_catalog(title, author, subject, " | ".join(hit.title for hit in hits))
    return _hit_rows(hits)


def _log_catalog(title: str | None, author: str | None, subject: str | None, titles: str) -> None:
    """Record the catalog fields and the titles that came back."""
    logfire.info(
        "Catalog search title={title} author={author} subject={subject} titles={titles}",
        title=title or "",
        author=author or "",
        subject=subject or "",
        titles=titles,
    )


@harness_agent.tool(prepare=_within_budget)
async def search_web(ctx: RunContext[SearchDeps], query: str) -> list[dict[str, str]] | dict[str, str]:
    """Search the web for a thin clue: a word from the title, a subject, or a description.

    Include the title word in the phrase. Use the pages to learn the real title and author,
    then look that book up in Open Library. A page is not a card.
    """
    deps = ctx.deps
    words = query.strip()
    if not words:
        return []
    await deps.report(searching_for(words))
    try:
        hits = await asyncio.to_thread(deps.web.search, words)
    except SearchUnavailable as error:
        _remember(deps, words, error.outcome)
        logfire.info("Web search phrase {query} titles={titles}", query=words, titles="")
        return {"error": error.outcome}
    outcome = "books came back" if hits else "nothing matched"
    _remember(deps, words, outcome)
    titles = " | ".join(hit.title for hit in hits)
    logfire.info("Web search phrase {query} titles={titles}", query=words, titles=titles)
    return [{"title": hit.title, "snippet": hit.snippet} for hit in hits]


def _books_from_hits(hits: list[CatalogHit]) -> list[BookOption]:
    """Return up to three records already found, when the searches run out first."""
    books: list[BookOption] = []
    seen: set[tuple[str, str]] = set()
    for hit in hits:
        key = (" ".join(hit.title.casefold().split()), " ".join(hit.author.casefold().split()))
        if key in seen:
            continue
        seen.add(key)
        books.append(BookOption(title=hit.title, author=hit.author, year=hit.year, reason=""))
        if len(books) == MAX_BOOKS:
            break
    return books


def _kept_books(books: list[BookOption], hits: list[CatalogHit]) -> list[BookOption]:
    """Return the model's books that match a hit from this turn."""
    chosen = kept_hits(books, hits)
    kept: list[BookOption] = []
    for hit in chosen:
        for book in books:
            if book in kept:
                continue
            same_title = " ".join(book.title.casefold().split()) == " ".join(hit.title.casefold().split())
            same_author = " ".join(book.author.casefold().split()) == " ".join(hit.author.casefold().split())
            if same_title and same_author:
                kept.append(book)
                break
    return kept


async def run_harness(
    request: FinderRequest,
    model: Model,
    deps: SearchDeps,
    *,
    limit: int | None = None,
) -> FinderAnswer:
    """Run the search tools, then keep only books Open Library returned this turn."""
    logfire.info("Member line {line}", line=request.turns[-1].text)
    cap = search_step_limit() if limit is None else limit
    deps.limit = cap
    try:
        result = await harness_agent.run(
            prompt_for(request) + f"\nUse at most {cap} searches.",
            model=model,
            deps=deps,
            usage_limits=UsageLimits(tool_calls_limit=cap),
        )
    except UsageLimitExceeded:
        books = _books_from_hits(deps.hits)
        titles = [book.title for book in books]
        return FinderAnswer(reply=reply_for_cards("", titles, titles), books=books)
    named = result.output.books
    kept = _kept_books(named, deps.hits)
    reply = reply_for_cards(result.output.reply, [book.title for book in named], [book.title for book in kept])
    return FinderAnswer(reply=reply, books=kept)
