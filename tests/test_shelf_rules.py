from app.rules.shelf import (
    claims_on_shelf,
    names_a_shelf_book,
    without_false_shelf_claims,
)

SHELF = ["The Murder of Roger Ackroyd", "See me", "The seventh tower", "The Adventures of Sherlock Holmes [12 stories]"]


def test_a_shelf_claim_is_found_in_the_guides_own_words():
    assert claims_on_shelf("The Duchess Deal is already upon our shelf, so you need not add it again.")
    assert claims_on_shelf("That one is already on the shelf.")
    assert claims_on_shelf("Our shelf already holds it.")
    assert claims_on_shelf("It sits on your club's shelf, dear.")


def test_other_talk_of_the_shelf_is_not_a_claim():
    assert not claims_on_shelf("You can add it to the shelf with the button below.")
    assert not claims_on_shelf("Here are three books that fit.")


def test_a_shelf_book_is_named_without_its_bracketed_note_and_in_any_case():
    assert names_a_shelf_book("The Seventh Tower is already on the shelf.", SHELF)
    assert names_a_shelf_book("The Adventures of Sherlock Holmes is already on our shelf.", SHELF)
    assert not names_a_shelf_book("The Duchess Deal is already upon our shelf.", SHELF)


def test_the_duchess_deal_reply_loses_only_its_false_shelf_claim():
    reply = (
        "Alas, I cannot reveal how the tale ends, for that would spoil the magic of the reading. "
        "The Duchess Deal is already upon our shelf, so you need not add it again. "
        "Might I suggest you turn its pages yourself and see what fate awaits."
    )
    assert without_false_shelf_claims(reply, SHELF) == (
        "Alas, I cannot reveal how the tale ends, for that would spoil the magic of the reading. "
        "Might I suggest you turn its pages yourself and see what fate awaits."
    )


def test_a_true_shelf_claim_and_a_reply_with_none_are_unchanged():
    true_claim = "That sounds like The Seventh Tower.\nIt is already on the shelf, and The seventh tower is a fine pick!"
    assert without_false_shelf_claims(true_claim, SHELF) == true_claim
    assert without_false_shelf_claims("Tell me more.", SHELF) == "Tell me more."


def test_with_an_empty_shelf_every_shelf_claim_is_left_out():
    assert without_false_shelf_claims("Dead Wake is already on the shelf. Anything else?", []) == "Anything else?"
