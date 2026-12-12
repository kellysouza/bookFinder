"""How much of a guide's reply is read aloud."""

import re

MAX_SPOKEN_CHARS = 400
_SENTENCE_END = re.compile(r"[.!?](?=\s|$)")


def spoken_text(reply: str) -> str:
    """Return the reply as it is read aloud: spaces collapsed, at most 400 characters.

    A longer reply stops at the last full sentence that fits, so the guide never stops mid-word.
    With no sentence end in range, it stops at the last space. Each character read costs credits.
    """
    text = " ".join(reply.split())
    if len(text) <= MAX_SPOKEN_CHARS:
        return text
    head = text[:MAX_SPOKEN_CHARS]
    ends = [match.end() for match in _SENTENCE_END.finditer(head)]
    if ends:
        return head[: ends[-1]]
    return head.rsplit(" ", 1)[0]


def acted_text(text: str) -> str:
    """Put one acting cue in front of a line, for a model that reads cues as direction.

    A line that starts with "Hmm" or trails off with "..." is the guide thinking aloud to herself.
    A line that ends with "!" is delighted. Any other line is warm.
    """
    if text.startswith("Hmm") or text.endswith("..."):
        cue = "[thoughtful, muttering to herself]"
    elif text.endswith("!"):
        cue = "[delighted]"
    else:
        cue = "[warmly]"
    return f"{cue} {text}"
