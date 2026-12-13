"""When the guide may say a book is already on the shelf."""

import re
from collections.abc import Sequence

_SHELF_CLAIM = re.compile(
    r"\balready\b[^.!?]*\bshel(?:f|ves)\b"
    r"|\bshel(?:f|ves)\b[^.!?]*\balready\b"
    r"|\b(?:on|upon)\s+(?:the|our|your|this|the club's|your club's)\s+shel(?:f|ves)\b",
    re.IGNORECASE,
)


def claims_on_shelf(sentence: str) -> bool:
    """Return whether the sentence says a book is on the shelf, as in "it is already upon our shelf"."""
    return bool(_SHELF_CLAIM.search(sentence))


def _plain(text: str) -> str:
    """Return the text lowercased, with whitespace runs collapsed to one space."""
    return " ".join(text.casefold().split())


def _shelf_name(title: str) -> str:
    """Return the title as a reply would name it, without a bracketed note or a subtitle.

    "The Adventures of Sherlock Holmes [12 stories]" is named "the adventures of sherlock holmes".
    """
    return _plain(re.sub(r"\[[^\]]*\]", " ", title).split(":")[0])


def names_a_shelf_book(sentence: str, shelf_titles: Sequence[str]) -> bool:
    """Return whether the sentence names a book that is on the shelf."""
    text = _plain(sentence)
    return any(name and name in text for name in map(_shelf_name, shelf_titles))


def without_false_shelf_claims(reply: str, shelf_titles: Sequence[str]) -> str:
    """Return the reply without its sentences that say a book is on the shelf when it is not.

    The finder is told which shelf books are close in meaning to the member's words. That match is
    loose, so the model has said a book was "already upon our shelf" when no book by that title was.
    A shelf claim is kept only when the sentence names a book that is really on the shelf.
    A reply with no false claim is returned unchanged.
    """
    sentences = re.split(r"(?<=[.!?])\s+", reply.strip())
    kept = [
        sentence
        for sentence in sentences
        if not claims_on_shelf(sentence) or names_a_shelf_book(sentence, shelf_titles)
    ]
    if len(kept) == len(sentences):
        return reply
    return " ".join(kept)
