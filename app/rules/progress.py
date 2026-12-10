"""The status lines the member sees while a search runs, in the wizard's voice."""

def searching_for(phrase: str) -> str:
    """Return the status that names the search phrase."""
    return "Searching for " + " ".join(phrase.split())


def found_options(count: int) -> str:
    """Return the status that stays up while those books are confirmed."""
    if count == 1:
        return "The cauldron reveals 1 book. Consulting the archives."
    return f"The cauldron reveals {count} books. Consulting the archives."
