"""How the guide's read-back phrase may look."""

MAX_PHRASE_CHARS = 100
_DOUBLE_QUOTES = "\"“”"


def clean_phrase(phrase: str) -> str:
    """Return the phrase without double quotes or end punctuation, spaces collapsed.

    Apostrophes stay ("Pratchett's"); single quotes around the whole phrase go.

    A phrase longer than MAX_PHRASE_CHARS is dropped (an empty string), so the guide never reads a paragraph.
    """
    text = " ".join(phrase.split())
    text = "".join(char for char in text if char not in _DOUBLE_QUOTES).strip(" .!?,;:'‘’")
    if len(text) > MAX_PHRASE_CHARS:
        return ""
    return text
