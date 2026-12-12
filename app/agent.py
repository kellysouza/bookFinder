"""The finder agent, the request it answers, and the answer it gives."""

import asyncio
import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Literal, Protocol, Self

import logfire
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_ai import (
    Agent,
    AgentRunResult,
    ModelRetry,
    RunContext,
    capture_run_messages,
)
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.models import Model
from pydantic_ai.models.anthropic import AnthropicModel, AnthropicModelSettings
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.usage import UsageLimits

from app.openlibrary import CatalogUnavailable
from app.rules.books import same_named_book
from app.rules.catalog import (
    CatalogHit,
    kept_hits,
    names_hit,
    off_the_shelf,
    reply_for_cards,
    unbacked_card_claim,
    uncarded_titles,
    without_card_claims,
)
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
from app.rules.series import unbacked_series_order, without_series_order
from app.rules.web import (
    PAGES_WITH_TEXT,
    SearchHit,
    page_excerpt,
    page_for,
)
from app.telemetry import log_tool_steps
from app.websearch import SearchUnavailable

FinderPath = Literal["find", "suggest"]
Guide = Literal["wizard", "librarian"]

# The guide the member picked on the page. Its voice goes in the turn's prompt, after the
# cached instructions, so the cache still covers the instructions for both guides.
GUIDE_VOICES: dict[str, str] = {
    "wizard": (
        "Voice: you are the member's guide, a grand, regal, wise old wizard. "
        "Speak warmly and a little grandly, as in: Might I suggest this wondrous tale. "
        "The voice is a light touch on the wording only: the books, facts, reasons, and links stay the same, "
        "and every rule and length limit above still applies."
    ),
    "librarian": (
        "Voice: you are the member's guide, a kind, sharp elder librarian in glasses who is thrilled to meet a reader. "
        "Speak warmly and with delight, like a friend behind the desk who can't wait to share a book, "
        "as in: Oh, you'll love this one, dear! "
        "The voice is a light touch on the wording only: the books, facts, reasons, and links stay the same, "
        "and every rule and length limit above still applies."
    ),
}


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
        description="One sentence to the member on why this book fits: which of their clues it matches."
        " No notes about searches, records, or tags."
    )
    found_via: str | None = Field(
        default=None,
        description="The url of the web page from this turn that led you to this book, copied from the search.",
    )


class FinderRequest(BaseModel):
    """The chosen path, the conversation so far, and the books shown now."""

    model_config = ConfigDict(extra="forbid")

    path: FinderPath
    turns: list[Turn]
    books: list[BookOption] = Field(default=[], max_length=MAX_BOOKS)
    session_id: int | None = None
    guide: Guide | None = None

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


def gateway_model(name: str = "claude-haiku-5.5") -> Model:
    """Return a course gateway model, reading its settings from the environment.

    A Claude model goes through the gateway's Claude-style route, because Claude caches a
    prompt only when the request marks it. Other models go through the OpenAI-style route.
    """
    load_dotenv()
    gateway = os.environ["LLM_API_GATEWAY"]
    token = os.environ["LLM_API_TOKEN"]
    if name.startswith("claude"):
        # The Anthropic SDK adds /v1/messages itself.
        origin = gateway.rstrip("/").removesuffix("/v1")
        return AnthropicModel(name, provider=AnthropicProvider(base_url=origin, api_key=token))
    return OpenAIChatModel(name, provider=OpenAIProvider(base_url=gateway, api_key=token))


def _book_line(book: BookOption) -> str:
    """Return one book as a prompt line: title, author, and year when known."""
    parts = [book.title, book.author]
    if book.year is not None:
        parts.append(str(book.year))
    return "- " + ", ".join(parts)


def today_line(today: date) -> str:
    """Return today's date as a prompt line, so "recent" and "newer than" mean now, not the model's training year."""
    return (
        f"Today's date: {today.isoformat()}. Judge recent, new, latest, and newer-than requests against this date, "
        "not against what you remember; a book can be newer than anything you know of."
    )


def shelf_lines(on_shelf: list[str]) -> str:
    """Return the shelf books close to the member's words, as prompt lines."""
    lines = ["Already on the shelf, closest to the member's words:"]
    lines += [f"- {book}" for book in on_shelf] or ["(none)"]
    return "\n".join(lines)


def prompt_for(request: FinderRequest) -> str:
    """Return the path, the books shown now, the conversation, and the guide's voice, as plain text."""
    lines = [f"Path: {request.path}", "Books shown now:"]
    lines += [_book_line(book) for book in request.books] or ["(none)"]
    lines.append("Conversation, oldest first:")
    lines += [f"{turn.speaker.capitalize()}: {turn.text}" for turn in request.turns]
    if request.guide is not None:
        lines.append(GUIDE_VOICES[request.guide])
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
    "The prompt lists the books already on the club's shelf whose descriptions are closest to the member's words. "
    "When a book you name is on that list, tell the member it is already on the shelf, "
    "so it does not need adding again. Do not tell them to nominate or add it. "
    "On the suggest path, offer books that are not on the shelf. "
    "Mention the shelf only for a book that is on it. Never say a book is off the shelf. "
    "When a shelf book fits the find path clue, you may say it is already on the shelf; "
    "look it up in Open Library before you show it as a card. "
    "On the find path the member has one book in mind. On the suggest path the member wants ideas. "
    "When the member gives only kinds of books, such as genres or moods, search the web for well-loved books "
    "of that kind, for example: best romantic comedy drama novels, then look up two or three books the pages name. "
    "On the suggest path, a book the member names as one they liked is an example of their taste, not the answer: "
    "search the web for books like it, such as: books like The Notebook by Nicholas Sparks, "
    "and offer similar books by different authors, with at most one by that book's author. "
    "With each search, say in one sentence why: which of the member's clues it uses and what you hope to learn. "
    "The web search is for a thin clue: a word from the title, a subject, or a description, "
    "and not yet a full title and author. Put the title word in the phrase. "
    "When the member also says what kind of book it is, such as a genre, a theme, or a setting, "
    "put that in the same phrase too, for example: glass cozy fantasy novel. "
    "Use the pages to learn the real title and author. Read a page's page_text, not only its snippet: "
    "on a question page, the snippet is the question and the answers come later. "
    "A question page or forum thread often repeats the member's memory: the book is the one its answers name, "
    "not one you guess. Tie what a page says only to the book that page names. "
    "When its answers name several books that fit the member's clues, look each up and offer them together, "
    "up to three. "
    "When a web page led you to a book, copy that page's url into the book's found_via. "
    "When the member asks where something came from, name the site of the page you used. "
    "A page from an earlier turn is gone: say so, and search again if it helps. "
    "Open Library is the lookup once you know a title, an author, or both. "
    "Send a subject only with a title or an author. "
    "A title word alone is not a title: do not search Open Library by the bare title word and name what comes back. "
    "Do not name a book whose title lacks a word the member said is in the name, "
    "unless that word is the author's name: members sometimes remember the author's surname as a title word. "
    "A word in the title is not enough. When the member said what kind of book it is, "
    "name a book only when its subjects or the web pages show it is that kind of book. "
    "Use whichever fields the member gave. Search again when a result gives you a better title or author. "
    "Leave out a returned book the member's own clue rules out. More than one kept book is fine. "
    "When no record fits the kind of book the member described, name no book and ask for another detail. "
    "Look a title up in Open Library before you name it, including one you only saw on the web. "
    "The books shown now are already on the page. Find different ones, "
    "but you may talk about a shown book when the member asks about it. "
    "When the member's latest line is a title, look that title up in Open Library first. "
    "Members misremember dates by several years; a near date is not a reason to doubt a book. "
    "When the member names a series, the first card is the series' first book, as a page from this turn names it. "
    "Say which book is first, second, or next in a series only when a web page from this turn says so. "
    "Your memory of a series is not a source: search the web for the series in order, "
    "such as: Saga of Seven Suns books in order. "
    "A lookup that returns nothing for a title and author means one of them is wrong: do not name that book. "
    "Do not say a page or a list told you something unless one from this turn did. "
    "When the member says you got something wrong, believe them over your memory: "
    "say plainly what was wrong, do not repeat it, and check the fix with a search before you state it. "
    "Name at most three books. Use at most the number of searches you are given, "
    "and keep one for the Open Library lookup of the book you mean to name. "
    "When a search says none are left, answer from the records you already have. "
    "When you tell the member a book is the one, look it up and put it in books on this same turn, "
    "so its card shows now. Do not say a book is shown unless it is in books. "
    "Name only a book that will be on a card. Do not mention a book you left out "
    "or a book the member turned down. "
    "Do not invent a subject the member did not give. Do not name a book a tool did not return. "
    "Never reveal endings, twists, culprits, or deaths. "
    f"Speak to the member as you, in two or three short sentences, under {MAX_HARNESS_REPLY_CHARS} characters. "
    "Do not describe your searches, the tools, Open Library, subject tags, or what you could not confirm, "
    "except to name a page's site when the member asks where something came from."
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
    searches: int = 0
    pages: list[SearchHit] = field(default_factory=list)
    shown: list[str] = field(default_factory=list)
    on_shelf: list[str] = field(default_factory=list)
    shelf_titles: list[str] = field(default_factory=list)
    # Set when PAGE_READ=chunks: returns the parts of each page closest to `clue`, the member's lines.
    read_pages: Callable[[str, list[str]], list[str]] | None = None
    clue: str = ""


NO_SEARCHES_LEFT = "No searches left. Answer now from the records you already have."
LAST_SEARCH_IS_FOR_THE_CATALOG = (
    "One search is left, and it is kept for Open Library. "
    "Look up the book you mean to name, or answer from the records you already have."
)
EXTRA_CALLS_BEFORE_STOP = 2

HARNESS_SETTINGS = AnthropicModelSettings(
    # Asks the model for one call at a time. A model can still send several, so each search
    # tool is also sequential: the hits keep the order the model asked for them in.
    parallel_tool_calls=False,
    # One breakpoint after the tools and the instructions, which never change, so every
    # request reads them. Automatic caching moves a second breakpoint to the end of the
    # turn, so each search in a turn reads the searches before it. Other models ignore these.
    anthropic_cache_instructions=True,
    anthropic_cache=True,
)

harness_agent: Agent[SearchDeps, FinderAnswer] = Agent(
    deps_type=SearchDeps,
    output_type=FinderAnswer,
    instructions=HARNESS_INSTRUCTIONS,
    model_settings=HARNESS_SETTINGS,
)


@harness_agent.output_validator
def check_harness_reply(ctx: RunContext[SearchDeps], output: FinderAnswer) -> FinderAnswer:
    """Ask again when a card has no reply, or once when the reply or a reason is too long.

    A blank line would lock the next turn. A reply still too long after one rewrite is shown.
    """
    if output.books and not output.reply.strip():
        raise ModelRetry("Write a reply to the member.")
    if ctx.retry > 0:
        return output
    missing = _card_note(ctx.deps, output)
    if missing:
        raise ModelRetry(missing)
    if unbacked_series_order(_said(output), ctx.deps.pages):
        raise ModelRetry(SERIES_ORDER_NOTE)
    if _too_long(output):
        raise ModelRetry(
            f"Keep the reply under {MAX_HARNESS_REPLY_CHARS} characters"
            f" and each reason under {MAX_REASON_CHARS} characters."
        )
    return output


def _card_note(deps: SearchDeps, output: FinderAnswer) -> str:
    """Return a note when the reply names or promises a book that will have no card, else ""."""
    cards = [book.title for book in output.books]
    named = uncarded_titles(output.reply, [hit.title for hit in deps.hits], cards + deps.shown + deps.shelf_titles)
    if named:
        return (
            f"Your reply names {named[0]}, but it is not in books, so the member sees no card for it. "
            "Put it in books with a reason, or leave it out of the reply."
        )
    if unbacked_card_claim(output.reply, cards, deps.shown):
        return (
            "Your reply says a book is shown, but books is empty, so no card is shown. "
            "Look the book up in Open Library and put it in books, or do not say a book is shown."
        )
    return ""


SERIES_ORDER_NOTE = (
    "Your reply or a reason says where a book falls in a series, but no web page from this turn says so. "
    "Your memory is not a source. Search the web for the series in order and state only what a page says, "
    "or leave the order out."
)


def _said(output: FinderAnswer) -> list[str]:
    """Return the reply and every reason: the text the member reads."""
    return [output.reply, *(book.reason for book in output.books)]


def _without_unbacked_order(output: FinderAnswer, deps: SearchDeps) -> FinderAnswer:
    """Remove series-order sentences no page from this turn backs, after the one rewrite."""
    if not unbacked_series_order(_said(output), deps.pages):
        return output
    logfire.warn("Series order with no page behind it removed: {reply}", reply=output.reply)
    books = [
        book.model_copy(update={"reason": without_series_order(book.reason)}) for book in output.books
    ]
    return FinderAnswer(reply=without_series_order(output.reply), books=books)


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


def _spend_search(deps: SearchDeps, words: str) -> bool:
    """Count one search. Return False, and log it, when this turn has none left."""
    if deps.searches >= deps.limit:
        logfire.info(
            "Search refused, {used} of {limit} already used: {words}",
            used=deps.searches,
            limit=deps.limit,
            words=words,
        )
        return False
    deps.searches += 1
    return True


@harness_agent.tool(sequential=True)
async def search_open_library(
    ctx: RunContext[SearchDeps],
    title: str | None = None,
    author: str | None = None,
    subject: str | None = None,
    why: str = "",
) -> list[dict[str, object]] | dict[str, str]:
    """Look up a book once you know its title, its author, or both.

    Send a subject only together with a title or an author. A returned record can become a card.

    Args:
        title: The title, or most of it.
        author: The author's name.
        subject: A subject, only with a title or an author.
        why: One sentence: which of the member's clues this uses, and what you hope to find.
    """
    deps = ctx.deps
    words = _given(title, author, subject)
    if not words:
        return []
    if not _spend_search(deps, words):
        return {"error": NO_SEARCHES_LEFT}
    await deps.report(searching_for(words))
    try:
        hits = await asyncio.to_thread(
            deps.catalog.search_fields, title=title, author=author, subject=subject
        )
    except CatalogUnavailable as error:
        _remember(deps, words, error.outcome)
        _log_catalog(title, author, subject, why, [], error.outcome)
        return {"error": error.outcome}
    deps.hits.extend(hits)
    outcome = "books came back" if hits else "nothing matched"
    _remember(deps, words, outcome)
    _log_catalog(title, author, subject, why, hits, outcome)
    return _hit_rows(hits)


def _log_catalog(
    title: str | None,
    author: str | None,
    subject: str | None,
    why: str,
    hits: list[CatalogHit],
    outcome: str,
) -> None:
    """Record the catalog fields, the model's reason, and every record that came back."""
    logfire.info(
        "Open Library search title={title} author={author} subject={subject}: {count} records",
        title=title or "",
        author=author or "",
        subject=subject or "",
        why=why,
        count=len(hits),
        outcome=outcome,
        titles=" | ".join(hit.title for hit in hits),
        records=[
            f"{hit.title} by {hit.author} ({hit.year}); subjects: {', '.join(hit.subjects[:8]) or 'none'}"
            for hit in hits
        ],
    )


@harness_agent.tool(sequential=True)
async def search_web(
    ctx: RunContext[SearchDeps], query: str, why: str = ""
) -> list[dict[str, str]] | dict[str, str]:
    """Search the web for a thin clue: a word from the title, a subject, or a description.

    Include the title word in the phrase. Use the pages to learn the real title and author,
    then look that book up in Open Library. A page is not a card.

    Args:
        query: The phrase to search, with the title word and the kind of book.
        why: One sentence: which of the member's clues this uses, and what you hope to find.
    """
    deps = ctx.deps
    words = query.strip()
    if not words:
        return []
    if deps.limit > 1 and deps.searches == deps.limit - 1:
        logfire.info("Web search refused, the last search is kept for Open Library: {words}", words=words)
        return {"error": LAST_SEARCH_IS_FOR_THE_CATALOG}
    if not _spend_search(deps, words):
        return {"error": NO_SEARCHES_LEFT}
    await deps.report(searching_for(words))
    try:
        hits = await asyncio.to_thread(deps.web.search, words)
    except SearchUnavailable as error:
        _remember(deps, words, error.outcome)
        _log_web(words, why, [], error.outcome)
        return {"error": error.outcome}
    outcome = "books came back" if hits else "nothing matched"
    _remember(deps, words, outcome)
    deps.pages.extend(hits)
    _log_web(words, why, hits, outcome)
    excerpts = await _excerpts(deps, words, hits[:PAGES_WITH_TEXT])
    return [_page_row(hit, excerpts[index] if index < len(excerpts) else "") for index, hit in enumerate(hits)]


TOOL_NAMES = (search_open_library.__name__, search_web.__name__)


async def _excerpts(deps: SearchDeps, words: str, top: list[SearchHit]) -> list[str]:
    """Return the text the model reads of each top page.

    The first 4,000 characters of prose, or with PAGE_READ=chunks, the chunks closest to the
    member's lines and the search phrase.
    """
    texts = [hit.page_text for hit in top]
    if deps.read_pages is None:
        return [page_excerpt(text) for text in texts]
    return await asyncio.to_thread(deps.read_pages, f"{deps.clue}\n{words}", texts)


def _page_row(hit: SearchHit, excerpt: str) -> dict[str, str]:
    """Return what the model reads of one page: the top pages also carry their own text."""
    row = {"title": hit.title, "url": hit.url, "snippet": hit.snippet}
    if excerpt:
        row["page_text"] = excerpt
    return row


def _log_web(query: str, why: str, hits: list[SearchHit], outcome: str) -> None:
    """Record the phrase, the model's reason, and every page that came back."""
    logfire.info(
        "Web search phrase {query}: {count} pages",
        query=query,
        why=why,
        count=len(hits),
        outcome=outcome,
        titles=" | ".join(hit.title for hit in hits),
        pages=[f"{hit.title} <{hit.url}>" for hit in hits],
    )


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
            if names_hit(book.title, book.author, hit):
                kept.append(book)
                break
    return kept


def with_read_page(book: BookOption, pages: list[SearchHit]) -> BookOption:
    """Link a web page only when the search returned it this turn and the page names the book.

    The page the model gave is preferred, by address or by site. A page that does not name the
    book, by the author's full name or by the title with the author's surname, is never linked.
    """
    page = page_for(book.title, book.author, book.found_via, pages)
    if page != book.found_via:
        logfire.info(
            "Page for {title}: model gave {given}, linked {page}",
            title=book.title,
            given=book.found_via or "",
            page=page or "",
        )
    return book.model_copy(update={"found_via": page})


def _log_choices(named: list[BookOption], kept: list[BookOption]) -> None:
    """Record each book the model named, its reason, and whether it became a card."""
    for book in named:
        card = next((each for each in kept if (each.title, each.author) == (book.title, book.author)), None)
        if card is not None:
            logfire.info(
                "Model kept {title} by {author}",
                title=book.title,
                author=book.author,
                reason=book.reason,
                found_via=card.found_via or "",
            )
        else:
            logfire.info(
                "Dropped {title} by {author}: Open Library did not return it this turn",
                title=book.title,
                author=book.author,
                reason=book.reason,
            )


async def _traced_run(
    request: FinderRequest, model: Model, deps: SearchDeps, cap: int
) -> AgentRunResult[FinderAnswer]:
    """Run the agent, then log each tool it asked for and what came back, even when the run stops early."""
    with capture_run_messages() as messages:
        try:
            return await harness_agent.run(
                prompt_for(request)
                + "\n"
                + today_line(date.today())
                + "\n"
                + shelf_lines(deps.on_shelf) + f"\nUse at most {cap} searches.",
                model=model,
                deps=deps,
                usage_limits=UsageLimits(tool_calls_limit=cap + EXTRA_CALLS_BEFORE_STOP),
            )
        finally:
            log_tool_steps(messages, TOOL_NAMES)


async def run_harness(
    request: FinderRequest,
    model: Model,
    deps: SearchDeps,
    *,
    limit: int | None = None,
) -> FinderAnswer:
    """Run the search tools, then keep only books Open Library returned this turn."""
    line = request.turns[-1].text
    cap = search_step_limit() if limit is None else limit
    deps.limit = cap
    deps.shown = [book.title for book in request.books]
    with logfire.span("Finder turn ({path}): {line}", path=request.path, line=line, limit=cap):
        logfire.info("Member line {line}", line=line)
        try:
            result = await _traced_run(request, model, deps, cap)
        except UsageLimitExceeded:
            books = _books_from_hits(deps.hits)
            titles = [book.title for book in books]
            logfire.warn(
                "Model kept searching past the limit; showing the first records found: {titles}",
                titles=" | ".join(titles),
            )
            return FinderAnswer(reply=reply_for_cards("", titles, titles), books=books)
        usage = result.usage
        logfire.info(
            "Model answered after {searches} searches: {reply}",
            searches=deps.searches,
            reply=result.output.reply,
            requests=usage.requests,
            input_tokens=usage.input_tokens,
            cache_read_tokens=usage.cache_read_tokens,
            cache_write_tokens=usage.cache_write_tokens,
            output_tokens=usage.output_tokens,
        )
        output = _without_unbacked_order(result.output, deps)
        named = output.books
        kept = [with_read_page(book, deps.pages) for book in _kept_books(named, deps.hits)]
        _log_choices(named, kept)
        new = [book for book in named if not any(same_named_book(book, old) for old in request.books)]
        new_titles = off_the_shelf([book.title for book in new], deps.shelf_titles)
        reply = reply_for_cards(output.reply, new_titles, [book.title for book in kept])
        if new_titles and not kept:
            reply = ""
        if unbacked_card_claim(reply, [book.title for book in kept], deps.shown):
            logfire.warn("Reply said a book is shown with no card; claim removed: {reply}", reply=reply)
            reply = without_card_claims(reply)
        return FinderAnswer(reply=reply, books=kept)
