"""Which Open Library records may be shown, and where a summary comes from."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.rules.books import NamedBook, same_named_book
from app.rules.conversation import MAX_BOOKS, MAX_FINDER_REPLY_CHARS

MIN_USABLE_DESCRIPTION = 40
MIN_LATIN_LETTER_SHARE = 0.8
MAX_SUMMARY_CHARS = 500

ASK_FOR_MORE = (
    "I couldn't confirm that book. "
    "Can you share another detail, such as the author or a word from the title?"
)
SUGGEST_ASK_FOR_MORE = (
    "I don't have a book that fits that yet. "
    "Can you tell me a little more about the kind of book you want?"
)
KEPT_NOTE = "Here are a few that might fit."
SOME_TO_NOMINATE = "Here are some you could nominate."


@dataclass(frozen=True)
class CatalogRecord:
    """One book Open Library returned."""

    title: str
    author: str
    year: int | None
    page_count: int | None
    isbn: str | None
    description: str | None


@dataclass(frozen=True)
class CatalogHit:
    """One Open Library search hit, before its description is fetched."""

    title: str
    author: str
    year: int | None
    subjects: tuple[str, ...]
    page_count: int | None
    isbn: str | None
    work_key: str | None


def shown_summary(summary: str, gives_away_the_ending: bool) -> str:
    """Return the jacket text, or nothing when it reveals the ending, twist, or culprit.

    A sentence that talks about the summary, says the plot is missing, or says the writer does not know the story, is left out.
    """
    if gives_away_the_ending:
        return ""
    kept = [sentence for sentence in _sentences(summary.strip()) if not _about_the_summary(sentence)]
    return " ".join(kept)


def _sentences(summary: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", summary) if part.strip()]


_WRITER = (
    "this summary",
    "this description",
    "i don't know",
    "i do not know",
    "i cannot",
    "i can't",
    "i don't have",
    "i do not have",
)
_PLOT_WORDS = ("plot", "detail", "story", "synopsis")
_GAP_PHRASES = ("not available", "unavailable", "not included", "not provided", "not known")
_TELLING_WORDS = ("summary", "description", "synopsis", "included", "provided", "omitted")


def _about_the_summary(sentence: str) -> bool:
    text = sentence.lower()
    if any(phrase in text for phrase in _WRITER):
        return True
    if not _has_any(text, _PLOT_WORDS):
        return False
    if _has_any(text, _GAP_PHRASES) and _has_any(text, _TELLING_WORDS):
        return True
    return re.search(r"\bno\b.{0,40}\bavailable\b", text) is not None


def _has_any(text: str, phrases: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(phrase)}", text) for phrase in phrases)


def description_is_usable(description: str | None) -> bool:
    """Return whether an Open Library description can be rewritten as the summary.

    A usable description has at least 40 characters, and at least four in five
    of its letters are basic Latin letters. A missing, tiny, or non-English
    description is not usable.
    """
    if description is None:
        return False
    text = description.strip()
    if len(text) < MIN_USABLE_DESCRIPTION:
        return False
    letters = [char for char in text if char.isalpha()]
    if not letters:
        return False
    latin = sum(1 for char in letters if ("A" <= char <= "Z") or ("a" <= char <= "z"))
    return latin / len(letters) >= MIN_LATIN_LETTER_SHARE


def _same_text(left: str, right: str) -> bool:
    """Return whether the two strings match, ignoring case and extra spaces."""
    return " ".join(left.casefold().split()) == " ".join(right.casefold().split())


def kept_hits(books: Sequence[NamedBook], hits: Sequence[CatalogHit]) -> list[CatalogHit]:
    """Return this turn's hits the model kept, in the model's order.

    Title and author must match aside from case and spacing. A leading "The" or "A" is part of the title. At most three are kept.
    """
    kept: list[CatalogHit] = []
    for book in books:
        if len(kept) == MAX_BOOKS:
            break
        for hit in hits:
            if _same_text(book.title, hit.title) and _same_text(book.author, hit.author):
                kept.append(hit)
                break
    return kept


def same_book(title: str, author: str, other_title: str, other_author: str) -> bool:
    """Return whether two title-and-author pairs are the same book."""
    left = _Named(title, author)
    right = _Named(other_title, other_author)
    if same_named_book(left, right):
        return True
    return _titles_match(title, other_title) and _authors_match(author, other_author)


def chosen_record(
    named: CatalogRecord | None, newest: CatalogRecord | None, wants_newest: bool
) -> CatalogRecord | None:
    """Return the record to show, preferring a later Open Library year when asked.

    The later record is used only when it names the same author.
    """
    if not wants_newest or newest is None:
        return named
    if named is None:
        return newest
    newest_year = newest.year if newest.year is not None else -1
    named_year = named.year if named.year is not None else -1
    if newest_year > named_year and _authors_match(named.author, newest.author):
        return newest
    return named


def keep_record(book: NamedBook, record: CatalogRecord | None, wants_newest: bool) -> bool:
    """Return whether this Open Library record may be shown for the named book."""
    if record is None:
        return False
    if same_book(book.title, book.author, record.title, record.author):
        return True
    return wants_newest and _authors_match(book.author, record.author)


def reply_for_cards(reply: str, named_titles: list[str], kept_titles: list[str]) -> str:
    """Return a reply that names only the cards that will be shown.

    A reply that names a dropped book, or that counts a different number of books, is replaced.
    A reply that already names only the cards is kept.
    """
    if not kept_titles:
        return reply
    if not reply.strip():
        return _names_only(kept_titles)
    dropped = [title for title in named_titles if not _listed(title, kept_titles)]
    counts = stated_counts(reply)
    names_a_dropped_book = any(_mentions(reply, title) for title in dropped)
    counts_other_books = bool(counts) and counts != {len(kept_titles)}
    if names_a_dropped_book or counts_other_books:
        return _names_only(kept_titles)
    return reply


def _listed(title: str, titles: list[str]) -> bool:
    """Return whether this title is one of the cards, ignoring case and extra spaces."""
    folded = " ".join(title.casefold().split())
    return any(" ".join(kept.casefold().split()) == folded for kept in titles)


def _mentions(reply: str, title: str) -> bool:
    """Return whether the reply names this title."""
    return " ".join(title.casefold().split()) in " ".join(reply.casefold().split())


def _names_only(titles: list[str]) -> str:
    """Return a reply that names these cards and no other book."""
    if len(titles) == 1:
        text = f"Here is {titles[0]}."
    elif len(titles) == 2:
        text = f"Here are {titles[0]} and {titles[1]}."
    else:
        text = "Here are " + ", ".join(titles[:-1]) + ", and " + titles[-1] + "."
    if len(text) > MAX_FINDER_REPLY_CHARS:
        return KEPT_NOTE
    return text


def reply_after_check(reply: str, named_count: int, kept_count: int, path: str = "find") -> str:
    """Return the reply after books Open Library did not confirm are dropped.

    When nothing is confirmed, the reply asks for more and names no book.
    A suggestion asks about the kind of book. A search for one book asks for another detail.
    When some are dropped, the reply says only the confirmed books were kept.
    """
    if named_count > 0 and kept_count == 0:
        if path == "suggest":
            return SUGGEST_ASK_FOR_MORE
        return ASK_FOR_MORE
    if kept_count < named_count:
        return KEPT_NOTE
    return reply


_COUNT_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight"}


def stated_counts(reply: str) -> set[int]:
    """Return the counts from one through eight that the reply states."""
    found: set[int] = set()
    for number, word in _COUNT_WORDS.items():
        if re.search(rf"\b({word}|{number})\b", reply, re.IGNORECASE):
            found.add(number)
    return found


def suggestion_reply(reply: str, kept_count: int) -> str:
    """Return a suggestion reply whose count is the number of cards.

    No cards asks for more. A reply that states exactly that count is kept.
    Any other reply says some books could be nominated, without a number.
    """
    if kept_count == 0:
        return SUGGEST_ASK_FOR_MORE
    if stated_counts(reply) == {kept_count}:
        return reply
    return SOME_TO_NOMINATE


def summary_source_name(source: str) -> str:
    """Return the sentence the card shows for where the summary came from."""
    if source == "open_library":
        return "Open Library summary"
    if source == "model":
        return "AI generated summary"
    return "The summary is waiting for you to write it."


class _Named:
    def __init__(self, title: str, author: str) -> None:
        self.title = title
        self.author = author


_LEADING_ARTICLE = re.compile(r"^(the|a) ")


_NOT_A_TITLE = frozenset({
    "a", "an", "the", "and", "or", "of", "in", "on", "it", "its", "is", "was",
    "be", "to", "for", "with", "my", "i", "me", "you", "your", "name", "has",
    "had", "have", "title", "book", "called", "about", "something", "just",
    "think", "remember", "one", "this", "that", "from", "by", "so", "do", "did",
})


def title_queries(text: str) -> list[str]:
    """Return title-like words and phrases inside this line.

    The whole line does not have to be a title, and the line does not have to
    be short. A function word is not a title.
    """
    words = _collapsed(text).split()
    queries: list[str] = []
    span: list[str] = []

    def add(phrase: str) -> None:
        if phrase not in queries:
            queries.append(phrase)

    def flush() -> None:
        if len(span) > 1:
            add(" ".join(span))
        for word in span:
            add(word)
        span.clear()

    for word in words:
        if word in _NOT_A_TITLE or len(word) < 3:
            flush()
        else:
            span.append(word)
    flush()
    return queries


def title_in_line(line: str, title: str) -> bool:
    """Return whether a title-like word or phrase in the line is this catalog title."""
    return any(title_is_close(query, title) for query in title_queries(line))


def title_is_close(query: str, title: str) -> bool:
    """Return whether this catalog title is the book the member named.

    A leading "The" or "A" does not matter. One letter off still matches.
    A longer subtitle matches. A different book that only contains the word does not.
    """
    first = _bare_title(query)
    second = _bare_title(title)
    if not first or not second:
        return False
    if first == second or _one_apart(first, second):
        return True
    shorter, longer = (first, second) if len(first) <= len(second) else (second, first)
    return len(shorter) >= 8 and longer.startswith(shorter)


def _bare_title(text: str) -> str:
    """Return the title lowercased, without one leading "The" or "A"."""
    return _LEADING_ARTICLE.sub("", _collapsed(text), count=1)


def _one_apart(left: str, right: str) -> bool:
    """Return whether the strings differ by one inserted, removed, or replaced letter."""
    if abs(len(left) - len(right)) > 1:
        return False
    if len(left) == len(right):
        return sum(one != other for one, other in zip(left, right, strict=True)) == 1
    shorter, longer = (left, right) if len(left) < len(right) else (right, left)
    return any(shorter == longer[:index] + longer[index + 1 :] for index in range(len(longer)))


def _collapsed(text: str) -> str:
    """Return the text lowercased, with whitespace runs collapsed to one space."""
    return " ".join(text.lower().split())


def _titles_match(left: str, right: str) -> bool:
    """Return whether two titles match, including a longer subtitle."""
    first = _collapsed(left)
    second = _collapsed(right)
    if first == second:
        return True
    shorter, longer = (first, second) if len(first) <= len(second) else (second, first)
    return len(shorter) >= 8 and longer.startswith(shorter)


def _authors_match(left: str, right: str) -> bool:
    """Return whether two author strings name the same person."""
    first = _collapsed(left)
    second = _collapsed(right)
    if first == second:
        return True
    words = [word for word in first.split() if len(word) > 2]
    other = second.split()
    return bool(words) and all(word in other for word in words)
