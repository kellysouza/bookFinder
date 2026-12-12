"""Which Open Library records may be shown, their links, and where a summary comes from."""

import os
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.rules.books import NamedBook, same_named_book
from app.rules.conversation import MAX_BOOKS, MAX_FINDER_REPLY_CHARS

MIN_USABLE_DESCRIPTION = 40
MIN_LATIN_LETTER_SHARE = 0.8
MAX_SUMMARY_CHARS = 500
OPEN_LIBRARY_SITE = "https://openlibrary.org"

ASK_FOR_MORE = (
    "I couldn't confirm that book. "
    "Can you share another detail, such as the author or a word from the title?"
)
SUGGEST_ASK_FOR_MORE = (
    "I don't have a book that fits that yet. "
    "Can you tell me a little more about the kind of book you want?"
)
KEPT_NOTE = "Here are a few that might fit."
MIN_NAMED_TITLE_CHARS = 8
"""A shorter title, such as "It", is too common a phrase to count as naming the book."""


def title_match_mode() -> str:
    """Return who decides whether the model's title names an Open Library record: "rule" or "model".

    `TITLE_MATCH=model` lets the model declare match or no match. Anything else, or no value,
    keeps the rule in `names_hit`.
    """
    return "model" if os.environ.get("TITLE_MATCH", "").strip().lower() == "model" else "rule"


@dataclass(frozen=True)
class CatalogRecord:
    """One book Open Library returned."""

    title: str
    author: str
    year: int | None
    page_count: int | None
    isbn: str | None
    description: str | None
    work_key: str | None = None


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


def kept_hits(books: Sequence[NamedBook], hits: Sequence[CatalogHit]) -> list[CatalogHit]:
    """Return this turn's hits the model kept, in the model's order.

    The title must match aside from case and spacing, or one title is the other with a subtitle
    added. The author matches when each name the model gave longer than two letters is in the
    record's author, so "Shannon Chakraborty" names "Shannon A. Chakraborty". A leading "The" or "A" is part of the title. At most three are kept.
    """
    kept: list[CatalogHit] = []
    for book in books:
        if len(kept) == MAX_BOOKS:
            break
        for hit in hits:
            if names_hit(book.title, book.author, hit):
                kept.append(hit)
                break
    return kept


def names_hit(title: str, author: str, hit: CatalogHit) -> bool:
    """Return whether this title and author name the hit, allowing an added subtitle or middle initial."""
    return _authors_match(author, hit.author) and _titles_match(title, hit.title)


def rule_titles_match(title: str, record_title: str) -> bool:
    """Return the rule's answer for two titles, used when the model's answer is not available."""
    return _titles_match(title, record_title)


def same_titles(title: str, record_title: str) -> bool:
    """Return whether two titles are the same aside from case and spacing."""
    return _collapsed(title) == _collapsed(record_title)


def authors_match(author: str, record_author: str) -> bool:
    """Return whether the model's author names the record's author."""
    return _authors_match(author, record_author)


def same_book(title: str, author: str, other_title: str, other_author: str) -> bool:
    """Return whether two title-and-author pairs are the same book."""
    left = _Named(title, author)
    right = _Named(other_title, other_author)
    if same_named_book(left, right):
        return True
    return _titles_match(title, other_title) and _authors_match(author, other_author)


def reply_without_cards(reply: str, named_titles: list[str], ask_for_more: str) -> str:
    """Return the reply for a turn with no card.

    When the model named no book, its own reply answers the member, such as a question about
    an earlier card. When it named a book that was dropped, or wrote nothing, the ask-for-more
    line is shown instead, so the reply never offers a book that is not on the page.
    """
    if named_titles or not reply.strip():
        return ask_for_more
    return reply


def off_the_shelf(titles: list[str], shelf_titles: Sequence[str]) -> list[str]:
    """Return the titles that are not books already on the shelf.

    The finder may tell the member a book is already on the shelf without showing a card for it,
    so a shelf book the reply names is not a dropped book.
    """
    return [title for title in titles if not _listed(title, list(shelf_titles))]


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
    """Return whether this title is one of the cards, ignoring case and spacing, or allowing an added ending.

    The model's "Hidden Empire" is the card Open Library titles "Hidden Empires", the same way a
    title with its subtitle added still names the record.
    """
    return any(_titles_match(title, kept) for kept in titles)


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


_COUNT_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight"}


_OFFERING = r"(?:here are|here is|i found|found|these|i have|try)"
_OFFERED = r"(?:books?|options?|suggestions?|matches|picks?|titles?|novels?)\s+(?:that|for|you|which|to|like)"


def stated_counts(reply: str) -> set[int]:
    """Return the counts from one through eight that the reply offers as cards.

    A count counts only where it offers books, as in "here are two books" or "three books that fit".
    A fact about a book, such as "the series has six books", is not a count of cards.
    """
    found: set[int] = set()
    for number, word in _COUNT_WORDS.items():
        amount = rf"(?:{word}|{number})"
        offered = rf"\b{_OFFERING}\s+(?:the\s+|these\s+)?{amount}\b|\b{amount}\s+{_OFFERED}\b"
        if re.search(offered, reply, re.IGNORECASE):
            found.add(number)
    return found


_CARD_CLAIM = re.compile(
    r"\b(?:shown|pictured|listed|added)\s+(?:above|below|here|on the page)\b"
    r"|\bon (?:the|your) cards?\b|\bcards? (?:above|below)\b",
    re.IGNORECASE,
)


def claims_a_card(reply: str) -> bool:
    """Return whether the reply says a book is shown on the page, as in "the 1970 original is shown above"."""
    return bool(_CARD_CLAIM.search(reply))


def without_card_claims(reply: str) -> str:
    """Return the reply without its sentences that say a book is shown on the page."""
    sentences = re.split(r"(?<=[.!?])\s+", reply.strip())
    return " ".join(sentence for sentence in sentences if not claims_a_card(sentence))


def unbacked_card_claim(reply: str, card_titles: Sequence[str], shown_titles: Sequence[str]) -> bool:
    """Return whether the reply says a book is shown when this turn has no card and it names no shown book."""
    if card_titles or not claims_a_card(reply):
        return False
    return not any(_mentions(reply, title) for title in shown_titles)


def uncarded_titles(reply: str, hit_titles: Sequence[str], card_titles: Sequence[str]) -> list[str]:
    """Return this turn's Open Library titles the reply names that are not cards.

    A book named in the reply as the answer, with no card, leaves the member to ask again
    before it is shown.
    """
    found: list[str] = []
    for title in hit_titles:
        if len(title) < MIN_NAMED_TITLE_CHARS or _listed(title, list(card_titles)) or title in found:
            continue
        if _mentions(reply, title):
            found.append(title)
    return found


def summary_source_name(source: str) -> str:
    """Return the sentence the card shows for where the summary came from."""
    if source == "open_library":
        return "Summary rewritten from the Open Library description."
    if source == "model":
        return "Summary written by AI, with no source to check it against."
    return "The summary is waiting for you to write it."


def open_library_url(work_key: str | None) -> str | None:
    """Return the Open Library page for this work, or None when the key is not a work key.

    A work key looks like /works/OL27448W: the prefix and then letters and digits only.
    """
    if work_key is None or re.fullmatch(r"/works/OL\d+W", work_key) is None:
        return None
    return OPEN_LIBRARY_SITE + work_key


def web_page_url(url: str | None) -> str | None:
    """Return a web page address the card may link to: http or https with a host, or None."""
    if url is None:
        return None
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    return url.strip()


def web_page_site(url: str | None) -> str | None:
    """Return the site name shown for a web page, such as scifi.stackexchange.com."""
    checked = web_page_url(url)
    if checked is None:
        return None
    host = urlsplit(checked).hostname or ""
    return host.removeprefix("www.")


class _Named:
    def __init__(self, title: str, author: str) -> None:
        self.title = title
        self.author = author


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


def _author_words(text: str) -> str:
    """Return the name lowercased, without accents, with periods as spaces, so "N.K. Le Carré" reads "n k le carre"."""
    plain = "".join(
        char for char in unicodedata.normalize("NFKD", text) if not unicodedata.combining(char)
    )
    return _collapsed(plain.replace(".", " "))


def _authors_match(left: str, right: str) -> bool:
    """Return whether two author strings name the same person, ignoring accents and how initials are spaced."""
    first = _author_words(left)
    second = _author_words(right)
    if first == second:
        return True
    words = [word for word in first.split() if len(word) > 2]
    other = second.split()
    return bool(words) and all(word in other for word in words)
