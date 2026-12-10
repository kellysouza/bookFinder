"""Stored sessions, books, nominations, and description embeddings."""

from dataclasses import dataclass
from typing import Protocol

from psycopg import Connection

from app.embeddings import Embedder, FakeEmbedder, content_hash
from app.rules.catalog import CatalogRecord, same_book
from app.rules.nomination import ALREADY_SAVED, rejection_message
from app.rules.search import (
    LOWEST_SHOWN,
    SIMILARITY_THRESHOLD,
    close_to_best,
    cosine_similarity,
    matches_name,
    name_matches_first,
    passes_threshold,
)
from db import queries


class SaveRejected(Exception):
    """A save was refused. The nominations already stored are unchanged."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class SavedBook:
    """One nomination the member can reopen, or delete by its id."""

    id: int
    title: str
    author: str
    page_count: int | None
    member_description: str


@dataclass(frozen=True)
class PassageHit:
    """One stored description that matched a meaning search."""

    body: str
    source: str
    title: str | None
    score: float


class FinderStore(Protocol):
    """What the finder reads and writes. Postgres is the production store."""

    def meeting_is_accepting(self) -> bool:
        """Return whether a save may add a nomination."""

    def begin_session(self, request: str) -> int:
        """Store one search conversation and return its id."""

    def remember_search(self, session_id: int, words: str, outcome: str) -> None:
        """Store one catalog lookup."""

    def remember_member_text(self, session_id: int, text: str) -> None:
        """Keep a later member line on the session. It is embedded when the book is saved."""

    def remember_work(self, session_id: int, record: CatalogRecord) -> int:
        """Store a confirmed book and its Open Library description."""

    def save_nomination(
        self, session_id: int | None, record: CatalogRecord, member_description: str
    ) -> None:
        """Store the description the member saved. Raises SaveRejected when the session already has one."""

    def nominations(self) -> list[SavedBook]:
        """Return the saved nominations, oldest first."""

    def delete_nomination(self, nomination_id: int) -> bool:
        """Delete one nomination and its saved description. Return False when it is not stored."""

    def search(self, query: str) -> list[PassageHit]:
        """Return stored descriptions close in meaning to the query."""

    def search_nominations(self, query: str) -> list[SavedBook]:
        """Return the nominations whose title or author has the query, then those close in meaning."""


def save_book(store: FinderStore, session_id: int | None, record: CatalogRecord, member_description: str) -> None:
    """Save a nomination when the meeting is open and the record has a title and author.

    A rejection raises SaveRejected and writes nothing.
    """
    message = rejection_message(store.meeting_is_accepting(), record.title, record.author, member_description)
    if message is not None:
        raise SaveRejected(message)
    store.save_nomination(session_id, record, member_description)


def _belongs_to(
    source: str, work_id: int | None, session_id: int | None, nominated_work: int, nominated_session: int | None
) -> bool:
    """Return whether a stored passage describes this nomination.

    The book's descriptions count, and so do the lines typed in the session that saved it.
    """
    if source == "member_typed":
        return session_id is not None and session_id == nominated_session
    return work_id == nominated_work


def _by_name(shelf: list[SavedBook], query: str) -> list[SavedBook]:
    """Return the books on the shelf whose title or author has the query, oldest first."""
    return [book for book in shelf if matches_name(query, book.title, book.author)]


class MemoryLibrary:
    """An in-memory store for tests. Search uses the fake embedder."""

    def __init__(self, embedder: Embedder | None = None) -> None:
        self.embedder = embedder or FakeEmbedder()
        self.accepting = True
        self.sessions: list[str] = []
        self.searches: list[tuple[int, str, str]] = []
        self.works: list[CatalogRecord] = []
        self._nominations: list[tuple[int, int | None, int, str]] = []
        self._next_nomination = 1
        self._passages: list[tuple[list[float], str, str, str | None, int | None, int | None]] = []
        self._hashes: set[str] = set()

    def meeting_is_accepting(self) -> bool:
        return self.accepting

    def begin_session(self, request: str) -> int:
        self.sessions.append(request)
        return len(self.sessions)

    def remember_search(self, session_id: int, words: str, outcome: str) -> None:
        self.searches.append((session_id, words, outcome))

    def remember_member_text(self, session_id: int, text: str) -> None:
        stored = self.sessions[session_id - 1]
        self.sessions[session_id - 1] = f"{stored}\n{text}"

    def remember_work(self, session_id: int, record: CatalogRecord) -> int:
        work_id = self._work_id(record)
        if record.description:
            self._add_passage(work_id, session_id, "open_library", record.description, record.title)
        return work_id

    def save_nomination(
        self, session_id: int | None, record: CatalogRecord, member_description: str
    ) -> None:
        if session_id is not None and any(saved == session_id for _, saved, _, _ in self._nominations):
            raise SaveRejected(ALREADY_SAVED)
        work_id = self._work_id(record)
        self._nominations.append((self._next_nomination, session_id, work_id, member_description))
        self._next_nomination += 1
        self._add_passage(work_id, session_id, "member_saved", member_description, record.title)
        if record.description:
            self._add_passage(work_id, session_id, "open_library", record.description, record.title)
        if session_id is not None:
            self._add_passage(None, session_id, "member_typed", self.sessions[session_id - 1], None)

    def nominations(self) -> list[SavedBook]:
        saved: list[SavedBook] = []
        for nomination_id, _session, work_id, description in self._nominations:
            record = self.works[work_id - 1]
            saved.append(
                SavedBook(nomination_id, record.title, record.author, record.page_count, description)
            )
        return saved

    def delete_nomination(self, nomination_id: int) -> bool:
        for stored in self._nominations:
            if stored[0] == nomination_id:
                self._nominations.remove(stored)
                _nomination, session_id, work_id, description = stored
                self._passages = [
                    passage
                    for passage in self._passages
                    if passage[1:3] != (description, "member_saved") or passage[4:6] != (work_id, session_id)
                ]
                return True
        return False

    def search(self, query: str) -> list[PassageHit]:
        if not query.strip():
            return []
        vector = self.embedder.embed([query])[0]
        hits: list[PassageHit] = []
        for stored, body, source, title, _work, _session in self._passages:
            score = cosine_similarity(vector, stored)
            if passes_threshold(score):
                hits.append(PassageHit(body, source, title, score))
        hits.sort(key=lambda hit: hit.score, reverse=True)
        return hits[:5]

    def search_nominations(self, query: str) -> list[SavedBook]:
        if not query.strip():
            return []
        named = _by_name(self.nominations(), query)
        return name_matches_first(named, self._by_meaning(query, named))

    def _by_meaning(self, query: str, named: list[SavedBook]) -> list[SavedBook]:
        vector = self.embedder.embed([query])[0]
        scored: list[tuple[float, SavedBook]] = []
        for (_id, session_id, work_id, _description), book in zip(self._nominations, self.nominations(), strict=True):
            scores = [
                cosine_similarity(vector, stored)
                for stored, _body, source, _title, work, session in self._passages
                if _belongs_to(source, work, session, work_id, session_id)
            ]
            if scores:
                scored.append((max(scores), book))
        return close_to_best(scored, named)[:5]

    def _work_id(self, record: CatalogRecord) -> int:
        for index, stored in enumerate(self.works, start=1):
            if same_book(record.title, record.author, stored.title, stored.author):
                return index
        self.works.append(record)
        return len(self.works)

    def _add_passage(
        self, work_id: int | None, session_id: int | None, source: str, text: str, title: str | None
    ) -> None:
        if not text.strip():
            return
        digest = content_hash(self.embedder.model, source, f"{work_id}:{session_id}", text)
        if digest in self._hashes:
            return
        self._hashes.add(digest)
        vector = self.embedder.embed([text])[0]
        self._passages.append((vector, text, source, title, work_id, session_id))


class PostgresLibrary:
    """The finder store backed by Postgres and pgvector."""

    def __init__(self, connection: Connection, embedder: Embedder) -> None:
        self._connection = connection
        self.embedder = embedder

    def meeting_is_accepting(self) -> bool:
        return queries.meeting_is_accepting(self._connection)

    def begin_session(self, request: str) -> int:
        return queries.insert_session(self._connection, request)

    def remember_search(self, session_id: int, words: str, outcome: str) -> None:
        queries.insert_search(self._connection, session_id, words, outcome)

    def remember_member_text(self, session_id: int, text: str) -> None:
        queries.append_session_request(self._connection, session_id, text)

    def remember_work(self, session_id: int, record: CatalogRecord) -> int:
        work_id = self._work_id(record)
        if record.description:
            self._add_passage(work_id, session_id, "open_library", record.description)
        return work_id

    def save_nomination(
        self, session_id: int | None, record: CatalogRecord, member_description: str
    ) -> None:
        if session_id is not None and queries.session_has_nomination(self._connection, session_id):
            raise SaveRejected(ALREADY_SAVED)
        work_id = self._work_id(record)
        if session_id is not None:
            queries.offer_work(self._connection, session_id, work_id)
        queries.insert_nomination(self._connection, work_id, session_id, member_description)
        self._add_passage(work_id, session_id, "member_saved", member_description)
        if record.description:
            self._add_passage(work_id, session_id, "open_library", record.description)
        if session_id is not None:
            typed = queries.session_request(self._connection, session_id)
            self._add_passage(None, session_id, "member_typed", typed)

    def nominations(self) -> list[SavedBook]:
        return [
            SavedBook(nomination_id, title, author, pages, description)
            for nomination_id, title, author, pages, description in queries.list_nominations(self._connection)
        ]

    def delete_nomination(self, nomination_id: int) -> bool:
        return queries.delete_nomination(self._connection, nomination_id)

    def search(self, query: str) -> list[PassageHit]:
        if not query.strip():
            return []
        vector = self.embedder.embed([query])[0]
        rows = queries.similar_passages(self._connection, vector, SIMILARITY_THRESHOLD, 5)
        return [PassageHit(body, source, title, score) for body, source, title, score in rows]

    def search_nominations(self, query: str) -> list[SavedBook]:
        if not query.strip():
            return []
        named = _by_name(self.nominations(), query)
        return name_matches_first(named, self._by_meaning(query, named))

    def _by_meaning(self, query: str, named: list[SavedBook]) -> list[SavedBook]:
        vector = self.embedder.embed([query])[0]
        rows = queries.similar_nominations(self._connection, vector, LOWEST_SHOWN, 5)
        return close_to_best([
            (score, SavedBook(nomination_id, title, author, pages, description))
            for nomination_id, title, author, pages, description, score in rows
        ], named)

    def embed_missing_descriptions(self) -> list[str]:
        """Store the descriptions of shelf books that have none stored, and return their titles.

        Rows added straight to the database, such as the seed rows, have no embeddings,
        so search by meaning cannot find them until this runs.
        """
        missing = queries.nominations_without_passages(self._connection)
        for work_id, session_id, title, member_description, open_library_description in missing:
            self._add_passage(work_id, session_id, "member_saved", member_description)
            if open_library_description:
                self._add_passage(work_id, session_id, "open_library", open_library_description)
        return [title for _work, _session, title, _member, _open_library in missing]

    def _work_id(self, record: CatalogRecord) -> int:
        found = queries.find_work_id(self._connection, record.title, record.author)
        if found is not None:
            return found
        work_id = queries.insert_work(
            self._connection, record.title, record.page_count, record.isbn, record.description
        )
        queries.link_author(self._connection, queries.author_id(self._connection, record.author), work_id)
        return work_id

    def _add_passage(self, work_id: int | None, session_id: int | None, source: str, text: str) -> None:
        if not text.strip():
            return
        digest = content_hash(self.embedder.model, source, f"{work_id}:{session_id}", text)
        vector = self.embedder.embed([text])[0]
        queries.insert_passage(self._connection, work_id, session_id, source, text, digest, vector)
