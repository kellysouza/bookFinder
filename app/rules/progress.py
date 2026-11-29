"""The plain status lines the member sees while a search runs."""

THINKING = "Thinking about your question"


def searching_for(phrase: str) -> str:
    """Return the status that names the search phrase."""
    return "Searching for " + " ".join(phrase.split())


def found_options(count: int) -> str:
    """Return the status that stays up while those books are confirmed."""
    if count == 1:
        return "Found 1 option. Looking up the details."
    return f"Found {count} options. Looking up the details."
