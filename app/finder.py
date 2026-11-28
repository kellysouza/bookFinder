"""Confirm the model's books in the catalog, then draft a summary for each one kept."""

from collections.abc import Awaitable, Callable
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai.models import Model

from app.agent import BookOption, FinderRequest, answer, search_phrase, suggest
from app.library import FinderStore
from app.openlibrary import CatalogUnavailable
from app.rules.books import asks_for_newest
from app.rules.catalog import (
    SUGGEST_ASK_FOR_MORE,
    CatalogRecord,
    chosen_record,
    keep_record,
    reply_after_check,
    suggestion_reply,
    summary_source_name,
)
from app.rules.conversation import MAX_BOOKS
from app.rules.web import SearchHit
from app.summary import SummarySource, write_summary
from app.websearch import SearchUnavailable

Summarize = Callable[[str, str, str, str | None, Model], Awaitable[tuple[str, SummarySource]]]
Phrase = Callable[[FinderRequest, Model], Awaitable[str]]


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
    """The lookup the finder uses. Open Library is the production catalog."""

    def lookup(self, title: str, author: str) -> CatalogRecord | None:
        """Return the record for this title and author, or None when nothing matches."""

    def newest_by_author(self, author: str) -> CatalogRecord | None:
        """Return that author's latest record, or None."""


def lookup_one(
    book: BookOption, catalog: Catalog, wants_newest: bool
) -> tuple[CatalogRecord | None, str]:
    """Return the record to show for one named book, and how the lookup ended.

    The outcome is one of the search table's allowed values.
    """
    try:
        named = catalog.lookup(book.title, book.author)
    except CatalogUnavailable as error:
        return None, error.outcome
    outcome = "books came back" if named is not None else "nothing matched"
    if not wants_newest:
        if keep_record(book, named, False):
            return named, outcome
        return None, outcome
    try:
        newest = catalog.newest_by_author(book.author)
    except CatalogUnavailable:
        newest = None
    chosen = chosen_record(named, newest, True)
    if keep_record(book, chosen, True):
        return chosen, "books came back"
    return None, outcome


def _session(store: FinderStore, request: FinderRequest) -> tuple[int, str]:
    member_text = request.turns[-1].text
    session_id = request.session_id
    if session_id is None:
        session_id = store.begin_session(member_text)
    else:
        store.remember_member_text(session_id, member_text)
    return session_id, member_text


async def prepare_suggestion(
    request: FinderRequest,
    model: Model,
    catalog: Catalog,
    store: FinderStore,
    search: WebSearch,
    summarize: Summarize,
    phrase: Phrase = search_phrase,
) -> InquireResult:
    """Search the web, keep books those results support, and show at most three."""
    session_id, member_text = _session(store, request)
    query = await phrase(request, model)
    try:
        hits = search.search(query)
    except SearchUnavailable as error:
        store.remember_search(session_id, query, error.outcome)
        return InquireResult(reply=SUGGEST_ASK_FOR_MORE, books=[], session_id=session_id)
    if not hits:
        store.remember_search(session_id, query, "nothing matched")
        return InquireResult(reply=SUGGEST_ASK_FOR_MORE, books=[], session_id=session_id)
    store.remember_search(session_id, query, "books came back")
    found = await suggest(request, hits, model)
    kept = _confirm_supported(found.books, catalog, store, session_id)
    reply = suggestion_reply(found.reply, len(kept))
    shown = await _summarize(kept, member_text, model, summarize)
    return InquireResult(reply=reply, books=shown, session_id=session_id)


def _confirm_supported(
    books: list[BookOption],
    catalog: Catalog,
    store: FinderStore,
    session_id: int,
) -> list[tuple[BookOption, CatalogRecord]]:
    kept: list[tuple[BookOption, CatalogRecord]] = []
    for book in books:
        if len(kept) == MAX_BOOKS:
            break
        record, outcome = lookup_one(book, catalog, False)
        store.remember_search(session_id, f"{book.title} {book.author}", outcome)
        if record is not None:
            kept.append((book, record))
    return kept


async def _summarize(
    kept: list[tuple[BookOption, CatalogRecord]],
    member_text: str,
    model: Model,
    summarize: Summarize,
) -> list[ShownBook]:
    shown: list[ShownBook] = []
    for book, record in kept:
        summary, source = await summarize(
            record.title, record.author, member_text, record.description, model
        )
        shown.append(_shown(book, record, summary, source))
    return shown


async def prepare(
    request: FinderRequest,
    model: Model,
    catalog: Catalog,
    store: FinderStore,
    summarize: Summarize = write_summary,
    search: WebSearch | None = None,
    phrase: Phrase = search_phrase,
) -> InquireResult:
    """Answer the member, keep only confirmed books, and store the search."""
    if request.path == "suggest":
        if search is None:
            return await _suggestion_without_search(request, store)
        return await prepare_suggestion(request, model, catalog, store, search, summarize, phrase)
    found = await answer(request, model)
    wants_newest = asks_for_newest(request.turns[-1].text)
    kept: list[tuple[BookOption, CatalogRecord]] = []
    searches: list[tuple[str, str]] = []
    for book in found.books:
        record, outcome = lookup_one(book, catalog, wants_newest)
        searches.append((f"{book.title} {book.author}", outcome))
        if record is not None:
            kept.append((book, record))
    reply = reply_after_check(found.reply, len(found.books), len(kept), request.path)
    session_id, member_text = _session(store, request)
    for words, outcome in searches:
        store.remember_search(session_id, words, outcome)
    shown = await _summarize(kept, member_text, model, summarize)
    return InquireResult(reply=reply, books=shown, session_id=session_id)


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
    )
