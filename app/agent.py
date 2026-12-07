"""The finder agent, the request it answers, and the answer it gives."""

import asyncio
import os
from collections.abc import Awaitable, Callable, Sequence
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
from app.rules.books import (
    NEWEST_NOTE,
    asks_for_newest,
    drop_books_already_shown,
    drop_unusable_books,
)
from app.rules.catalog import CatalogHit, kept_hits, reply_for_cards
from app.rules.conversation import (
    MAX_BOOKS,
    MAX_FINDER_REPLY_CHARS,
    MAX_MEMBER_LINE_CHARS,
    MAX_MEMBER_LINES,
    search_step_limit,
)
from app.rules.progress import searching_for
from app.rules.web import SearchHit, title_in_hits
from app.websearch import SearchUnavailable

MAX_CANDIDATES = 8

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
    reason: str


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


INSTRUCTIONS = (
    "The member is choosing a book to nominate for their book club. "
    "Path find: they have one book in mind and are describing it from memory. "
    "Path suggest: they want ideas. "
    "Do not hallucinate or invent books. "
    "Name only real, published books by their real authors, "
    "and leave out any you are not sure of. "
    "On every answer, return the current best list: keep shown books that still fit, "
    "drop ones the new clue rules out, and add better ones. "
    "One vague clue, such as only a first name, gets a question and no books. "
    "A full author name is enough for their best-known books, "
    "and several clues that together point to one book, such as a first name, "
    "a word from the title, and the genre, are enough to name it. "
    "For find, name one book when one fits, "
    "or up to three when several are equally likely. "
    "For suggest, name up to three. "
    "A kind of book they name has to be what the book is, not a side of it. "
    "A romance is a book whose point is the love story. "
    "Science fiction that only mentions a relationship is not a space romance. "
    "If you are not sure a book is that kind, leave it out of the list. "
    "The reason is one sentence the member reads about why the book fits. "
    "Never write that you are leaving a book out. "
    "A request too broad to choose from gets one question about what they like. "
    "Never mention a book that is not on a card, never think out loud, "
    "and never reveal endings, twists, culprits, or deaths. "
    "If you don't recognize a book they describe, name none and say: "
    "\"I don't recognize that one. It may be newer than what I know. "
    'Do you remember the author, or anything else about it?" '
    'For an author\'s "newest" or "latest", name the newest you know of. '
    "When one book fits, ask whether they would like to nominate it. "
    'When they say yes ("yes, that one"), tell them to check the title and author '
    "on the card, edit the summary if they want, and save it on this page. "
    "Do not ask anything else, and do not say it was saved."
)

MAX_MODEL_REPLY_CHARS = MAX_FINDER_REPLY_CHARS - len(NEWEST_NOTE) - 1

finder_agent: Agent[None, FinderAnswer] = Agent(
    output_type=FinderAnswer,
    instructions=INSTRUCTIONS,
)


class SearchPhrase(BaseModel):
    """The short web search written from the member's words."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=200)


class SuggestAnswer(BaseModel):
    """Books named from web results, before Open Library confirms them."""

    model_config = ConfigDict(extra="forbid")

    reply: str = Field(max_length=MAX_FINDER_REPLY_CHARS)
    books: list[BookOption] = Field(max_length=MAX_CANDIDATES)


PHRASE_INSTRUCTIONS = (
    "Write one short web search for books or novels. "
    "Keep what the member asked for, and clarify it when the wording is vague. "
    "Make clear that the results should be books or novels, "
    "so the search does not return movies or unrelated pages. "
    "Do not add a genre the member did not ask for, and do not follow a fixed template. "
    "When books already shown are listed, the member wants different books. "
    "Do not search for those titles."
)

SUGGEST_INSTRUCTIONS = (
    "The member wants a book to nominate. "
    "Name only books whose title appears in the web results, in the order those results support them. "
    "Leave out a book you are not sure the results support. "
    "When books already shown are listed, do not name them. "
    "The reason is one sentence about why the book fits. "
    "The reply may mention only books you return. "
    "If you say how many, that number is the number of books you return. "
    "Never reveal endings, twists, culprits, or deaths."
)

phrase_agent: Agent[None, SearchPhrase] = Agent(
    output_type=SearchPhrase,
    instructions=PHRASE_INSTRUCTIONS,
)

suggest_agent: Agent[None, SuggestAnswer] = Agent(
    output_type=SuggestAnswer,
    instructions=SUGGEST_INSTRUCTIONS,
)


@finder_agent.output_validator
def check_reply(output: FinderAnswer) -> FinderAnswer:
    """Ask again when the reply is blank or leaves no room for the newest note."""
    if not output.reply.strip():
        raise ModelRetry("Write a reply to the member.")
    if len(output.reply) > MAX_MODEL_REPLY_CHARS:
        raise ModelRetry(f"Keep the reply to at most {MAX_MODEL_REPLY_CHARS} characters.")
    return output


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


async def search_phrase(request: FinderRequest, model: Model) -> str:
    """Ask for one short search phrase. The member does not see it."""
    result = await phrase_agent.run(phrase_prompt(request), model=model)
    return result.output.query.strip()


def phrase_prompt(request: FinderRequest) -> str:
    """Return every member line, the path's search, and books a follow-up should replace."""
    lines = [turn.text for turn in request.turns if turn.speaker == "member"]
    if request.path == "find":
        lines.append("The member is describing one book. Search for that book.")
    else:
        lines.append("The member wants books of this kind. Search for books of that kind.")
    if request.books:
        shown = "; ".join(f"{book.title}, {book.author}" for book in request.books)
        lines.append(f"Books already shown, search for others: {shown}")
    return "\n".join(lines)


def suggest_prompt(request: FinderRequest, hits: Sequence[SearchHit]) -> str:
    """Return the web results, the books already shown, and the conversation."""
    lines = ["Web results:"]
    lines += [f"- {hit.title}: {hit.snippet}" for hit in hits]
    if request.path == "find":
        lines.append(
            "Return one book when the pages clearly support one, "
            "and up to three when several are equally likely."
        )
    if request.books:
        lines.append("Books already shown, leave them out:")
        lines += [f"- {book.title}, {book.author}" for book in request.books]
    lines.append("Conversation, oldest first:")
    lines += [f"{turn.speaker.capitalize()}: {turn.text}" for turn in request.turns]
    return "\n".join(lines)


async def suggest(
    request: FinderRequest,
    hits: Sequence[SearchHit],
    model: Model,
    model_settings: ModelSettings | None = None,
) -> SuggestAnswer:
    """Ask for books the web results support, then drop a book the results do not name."""
    result = await suggest_agent.run(
        suggest_prompt(request, hits), model=model, model_settings=model_settings
    )
    fresh = drop_books_already_shown(result.output.books, request.books)
    books = [book for book in drop_unusable_books(fresh) if title_in_hits(book.title, hits)]
    return SuggestAnswer(reply=result.output.reply, books=books)


async def answer(
    request: FinderRequest,
    model: Model,
    model_settings: ModelSettings | None = None,
) -> FinderAnswer:
    """Ask the finder agent, then clean its books and add the newest note when asked."""
    result = await finder_agent.run(
        prompt_for(request), model=model, model_settings=model_settings
    )
    books = drop_unusable_books(result.output.books)
    reply = result.output.reply
    last_member_line = request.turns[-1].text
    if books and asks_for_newest(last_member_line):
        reply = f"{reply} {NEWEST_NOTE}"
    return FinderAnswer(reply=reply, books=books)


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
    "Name only a book that will be on a card. Do not mention a book you left out. "
    "Do not invent a subject the member did not give. Do not name a book a tool did not return. "
    "Never reveal endings, twists, culprits, or deaths."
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
    calls: int = 0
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
def check_harness_reply(output: FinderAnswer) -> FinderAnswer:
    """Ask again when a card has no reply. A blank line would lock the next turn."""
    if output.books and not output.reply.strip():
        raise ModelRetry("Write a reply to the member.")
    return output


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
    deps.calls += 1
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
    deps.calls += 1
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
