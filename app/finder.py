"""Confirm the model's books in the catalog, then draft a summary for each one kept."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Protocol

import logfire
import psycopg
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.models import Model

from app.agent import BookOption, FinderRequest, SearchDeps, run_harness
from app.library import FinderStore, SavedBook
from app.openlibrary import CatalogUnavailable
from app.rules.books import drop_books_already_shown, drop_unusable_books
from app.rules.catalog import (
    ASK_FOR_MORE,
    SUGGEST_ASK_FOR_MORE,
    CatalogHit,
    CatalogRecord,
    kept_hits,
    names_hit,
    off_the_shelf,
    open_library_url,
    reply_for_cards,
    reply_without_cards,
    summary_source_name,
    unbacked_card_claim,
    web_page_site,
    web_page_url,
    without_card_claims,
)
from app.rules.conversation import MAX_BOOKS
from app.rules.progress import found_options
from app.rules.shelf import without_false_shelf_claims
from app.rules.web import SearchHit
from app.summary import SummarySource, write_summary

Summarize = Callable[[str, str, str, str | None, Model], Awaitable[tuple[str, SummarySource]]]
Progress = Callable[[str], Awaitable[None]]


async def _quiet(message: str) -> None:
    """Ignore a status line. The JSON route does not stream one."""
    return


class ShownBook(BaseModel):
    """One confirmed book, with the Open Library record and the summary source."""

    model_config = ConfigDict(extra="forbid")

    title: str
    author: str
    year: int | None
    reason: str
    page_count: int | None
    isbn: str | None
    open_library_description: str | None
    summary: str
    summary_source: SummarySource
    source_label: str
    open_library_url: str | None
    found_via_url: str | None = None
    found_via_site: str | None = None


class InquireResult(BaseModel):
    """The reply, the confirmed books, and the session that stored the search."""

    model_config = ConfigDict(extra="forbid")

    reply: str
    books: list[ShownBook] = Field(max_length=MAX_BOOKS)
    session_id: int


class WebSearch(Protocol):
    """The web search the suggestion path uses. Tavily is the production search."""

    def search(self, query: str) -> list[SearchHit]:
        """Return hits for this phrase, or raise SearchUnavailable."""


class Catalog(Protocol):
    """The field search the finder uses. Open Library is the production catalog."""

    def search_fields(
        self,
        *,
        title: str | None = None,
        author: str | None = None,
        subject: str | None = None,
    ) -> list[CatalogHit]:
        """Return hits for the fields the model sent."""

    def describe(self, hit: CatalogHit) -> CatalogRecord:
        """Return the record for this hit, including its description."""


def _session(store: FinderStore, request: FinderRequest) -> tuple[int, str]:
    member_text = request.turns[-1].text
    session_id = request.session_id
    if session_id is None:
        session_id = store.begin_session(member_text)
    else:
        store.remember_member_text(session_id, member_text)
    return session_id, member_text


def shelf_query(request: FinderRequest) -> str:
    """Return every line the member typed, the words the shelf is searched by meaning with."""
    return "\n".join(turn.text for turn in request.turns if turn.speaker == "member")


async def _near_on_shelf(store: FinderStore, request: FinderRequest) -> list[SavedBook]:
    """Return the shelf books closest in meaning to the member's words.

    A failed shelf search (the embeddings call or the database) leaves the list empty,
    so the turn still runs.
    """
    try:
        books = await asyncio.to_thread(store.search_nominations, shelf_query(request))
    except (OSError, ValueError, KeyError, psycopg.Error) as error:
        logfire.warn("Shelf check failed: {error}", error=str(error))
        return []
    near = [f"{book.title} by {book.author}" for book in books]
    logfire.info("Shelf books near the member's words: {books}", books=" | ".join(near))
    return books


async def _checked_reply(reply: str, store: FinderStore) -> str:
    """Return the model's reply without a shelf claim for a book that is not on the shelf.

    The whole shelf is read, not only the books near the member's words. When the shelf cannot
    be read, no shelf claim can be checked, so every one is left out.
    """
    try:
        shelf = await asyncio.to_thread(store.nominations)
    except (OSError, psycopg.Error) as error:
        logfire.warn("Shelf read for the reply check failed: {error}", error=str(error))
        shelf = []
    checked = without_false_shelf_claims(reply, [book.title for book in shelf])
    if checked != reply:
        logfire.info("Dropped a shelf claim for a book not on the shelf", model_reply=reply, reply=checked)
    return checked


def _described(catalog: Catalog, hit: CatalogHit) -> CatalogRecord:
    """Return the record. A failed description fetch still keeps the card."""
    try:
        return catalog.describe(hit)
    except CatalogUnavailable:
        return CatalogRecord(hit.title, hit.author, hit.year, hit.page_count, hit.isbn, None, hit.work_key)


def _book_for(hit: CatalogHit, books: list[BookOption]) -> BookOption:
    """Return the model book that matches this hit."""
    for book in books:
        if names_hit(book.title, book.author, hit):
            return book
    return BookOption(title=hit.title, author=hit.author, year=hit.year, reason="")


async def _summarize(
    kept: list[tuple[BookOption, CatalogRecord]],
    member_text: str,
    model: Model,
    summarize: Summarize,
) -> list[ShownBook]:
    written = await asyncio.gather(*[
        summarize(record.title, record.author, member_text, record.description, model)
        for _book, record in kept
    ])
    return [
        _shown(book, record, summary, source)
        for (book, record), (summary, source) in zip(kept, written, strict=True)
    ]


async def prepare(
    request: FinderRequest,
    model: Model,
    catalog: Catalog,
    store: FinderStore,
    summarize: Summarize = write_summary,
    search: WebSearch | None = None,
    report: Progress = _quiet,
) -> InquireResult:
    """Let the model search, then show the records from this turn that it kept."""
    if search is None:
        return await _suggestion_without_search(request, store)
    session_id, member_text = _session(store, request)
    shelf = await _near_on_shelf(store, request)
    deps = SearchDeps(
        catalog=catalog,
        web=search,
        store=store,
        session_id=session_id,
        hits=[],
        report=report,
        on_shelf=[f"{book.title} by {book.author}" for book in shelf],
        shelf_titles=[book.title for book in shelf],
    )
    found = await run_harness(request, model, deps)
    model_reply = await _checked_reply(found.reply, store)
    usable = drop_unusable_books(found.books)
    books = drop_books_already_shown(usable, request.books)
    _log_cleaned(found.books, usable, books)
    chosen = kept_hits(books, deps.hits)
    if not chosen:
        ask = ASK_FOR_MORE if request.path == "find" else SUGGEST_ASK_FOR_MORE
        reply = reply_without_cards(model_reply, off_the_shelf([book.title for book in books], deps.shelf_titles), ask)
        if unbacked_card_claim(reply, [], [book.title for book in request.books]):
            reply = without_card_claims(reply) or ask
        logfire.info("Reply shown, no new cards: {reply}", reply=reply, model_reply=found.reply)
        return InquireResult(reply=reply, books=[], session_id=session_id)
    await report(found_options(len(chosen)))
    records = await asyncio.gather(*[
        asyncio.to_thread(_described, catalog, hit) for hit in chosen
    ])
    paired = [(_book_for(hit, books), record) for hit, record in zip(chosen, records, strict=True)]
    shown = await _summarize(paired, member_text, model, summarize)
    logfire.info("Cards shown: {titles}", titles=" | ".join(book.title for book in shown))
    reply = reply_for_cards(
        model_reply,
        off_the_shelf([book.title for book in found.books], deps.shelf_titles),
        [book.title for book in shown],
    )
    logfire.info("Reply shown: {reply}", reply=reply, model_reply=found.reply)
    return InquireResult(reply=reply, books=shown, session_id=session_id)


def _log_cleaned(found: list[BookOption], usable: list[BookOption], new: list[BookOption]) -> None:
    """Record a book left out because it repeats, says it does not fit, or is already on the page."""
    for book in found:
        if book not in usable:
            logfire.info("Dropped {title}: blank, a repeat, or its reason says it does not fit", title=book.title)
        elif book not in new:
            logfire.info("Dropped {title}: already on the page", title=book.title)


async def watch(
    request: FinderRequest,
    model: Model,
    catalog: Catalog,
    store: FinderStore,
    summarize: Summarize,
    search: WebSearch | None,
) -> AsyncIterator[dict[str, object]]:
    """Yield each status line, then the finished search. Any failure is an error line."""
    queue: asyncio.Queue[object] = asyncio.Queue()

    async def report(message: str) -> None:
        await queue.put(message)

    async def run() -> None:
        try:
            result = await prepare(
                request, model, catalog, store, summarize, search, report
            )
        except AgentRunError:
            await queue.put(AgentRunError("The book finder model is unavailable."))
            return
        except Exception as error:
            # Anything else, such as a database error, still ends the stream with an error line.
            logfire.exception("The search failed: {error}", error=str(error))
            await queue.put(error)
            raise
        await queue.put(result)

    task = asyncio.create_task(run())
    try:
        while True:
            item = await queue.get()
            if isinstance(item, str):
                yield {"status": item}
                continue
            if isinstance(item, InquireResult):
                yield {"result": item.model_dump(mode="json")}
                return
            yield {"error": "unavailable"}
            return
    finally:
        # A page that stops listening (the member pressed Stop) ends the search, so it spends nothing more.
        if not task.done():
            task.cancel()
        # The failure is already logged and shown as an error line, so do not raise it again here.
        await asyncio.gather(task, return_exceptions=True)


async def _suggestion_without_search(request: FinderRequest, store: FinderStore) -> InquireResult:
    session_id, _member_text = _session(store, request)
    store.remember_search(session_id, request.turns[-1].text, "down")
    return InquireResult(reply=SUGGEST_ASK_FOR_MORE, books=[], session_id=session_id)


def _shown(book: BookOption, record: CatalogRecord, summary: str, source: SummarySource) -> ShownBook:
    year = record.year if record.year is not None else book.year
    return ShownBook(
        title=record.title,
        author=record.author,
        year=year,
        reason=book.reason,
        page_count=record.page_count,
        isbn=record.isbn,
        open_library_description=record.description,
        summary=summary,
        summary_source=source,
        source_label=summary_source_name(source),
        open_library_url=open_library_url(record.work_key),
        found_via_url=web_page_url(book.found_via),
        found_via_site=web_page_site(book.found_via),
    )
