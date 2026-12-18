"""Which member lines get the spoiler check, and the fixed line the guide answers a spoiler question with.

The finder prompt says never to reveal endings or deaths, but a follow-up such as
"does Rocky die?" was answered anyway ("Rocky survives"). A small separate call (`app/spoilers.py`)
reads each follow-up first; a spoiler question never reaches the finder.
"""

NO_SPOILERS = {
    "wizard": "That I cannot tell you! The tome keeps its secrets until you read it.",
    "librarian": "Oh, I can't tell you that, dear! You'll have to read it and find out.",
}
NO_SPOILERS_DEFAULT = "I can't tell you that! You'll have to read it and find out."


def is_checked_for_spoilers(member_lines: int) -> bool:
    """Return whether the member's latest line gets the spoiler check: only a follow-up does.

    The first message of a search is always a request for a book, so it goes straight to the finder.
    The evaluation cases are all first messages, so they are unaffected.
    """
    return member_lines >= 2


def no_spoilers_line(guide: str | None) -> str:
    """Return the guide's fixed no-spoilers line."""
    if guide is None:
        return NO_SPOILERS_DEFAULT
    return NO_SPOILERS.get(guide, NO_SPOILERS_DEFAULT)
