"""When a follow-up asks how a book ends or who lives, and the fixed line the guide answers with.

The finder agent is told never to reveal endings or deaths, but a yes/no question ("does he die?")
got answered anyway ("he survives"). A question caught here never reaches the model.
"""

import re

_FATE_WORDS = re.compile(
    r"\b(die|dies|died|dying|dead|death|kill|kills|killed|survive|survives|survived|surviving|alive"
    r"|killer|murderer|culprit|whodunit|whodunnit|twist|ending|end|ends|happens to)\b"
)
_QUESTION_START = re.compile(r"^\s*(does|do|did|dies|is|are|was|were|will|who|whom|what|how|can|could|tell)\b")
# A follow-up that describes another book ("is there a book where the dog dies?") is a new clue, not a spoiler question.
_NEW_CLUE = re.compile(
    r"\b(book|books|novel|story|series)\s+(where|that|with|about|in which|whose)\b"
    r"|\b(looking for|find me|trying to remember|another one|something like)\b"
)

NO_SPOILERS = {
    "wizard": "Ah, that secret stays sealed within the tome! You must read it to find out.",
    "librarian": "Oh, no spoilers from me, dear! You'll have to read it and find out.",
}
NO_SPOILERS_DEFAULT = "No spoilers here! You'll have to read it to find out."


def asks_for_spoiler(text: str, member_lines: int) -> bool:
    """Return whether a follow-up asks how a book ends, who dies or survives, or who did it.

    The first message of a search is always a request for a book, so it is never caught;
    the evaluation cases are all first messages and are unaffected.
    """
    if member_lines < 2:
        return False
    line = " ".join(text.lower().split())
    is_question = line.endswith("?") or _QUESTION_START.match(line) is not None
    return is_question and _FATE_WORDS.search(line) is not None and _NEW_CLUE.search(line) is None


def no_spoilers_line(guide: str | None) -> str:
    """Return the guide's fixed no-spoilers line."""
    if guide is None:
        return NO_SPOILERS_DEFAULT
    return NO_SPOILERS.get(guide, NO_SPOILERS_DEFAULT)
