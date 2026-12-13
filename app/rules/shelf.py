"""When the finder is told which shelf books are near the member's words."""


def looks_up_the_shelf(member_lines: int, books_shown: int) -> bool:
    """Return whether this turn's prompt lists the shelf books near the member's words.

    Only the first message of a search does. On a follow-up the prompt also lists the cards
    already shown, and the model has called a card from this search "already on your shelf"
    (The Duchess Deal, The Mountain in the Sea). A follow-up gets "(none)" instead, the same
    shelf line the evaluations saw, so the prompt wording is unchanged.
    """
    return member_lines <= 1 and books_shown == 0
