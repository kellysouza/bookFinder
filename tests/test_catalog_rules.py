import pytest

from app.agent import BookOption
from app.rules.books import asks_for_newest
from app.rules.catalog import (
    ASK_FOR_MORE,
    SUGGEST_ASK_FOR_MORE,
    CatalogHit,
    CatalogRecord,
    chosen_record,
    description_is_usable,
    keep_record,
    kept_hits,
    reply_after_check,
    reply_for_cards,
    same_book,
    shown_summary,
    title_in_line,
    title_is_close,
)


class _Book:
    def __init__(self, title: str, author: str) -> None:
        self.title = title
        self.author = author


def test_a_description_of_39_characters_is_not_usable():
    assert description_is_usable("a" * 39) is False


def test_a_latin_description_of_40_characters_is_usable():
    assert description_is_usable("a" * 40) is True


def test_a_non_latin_description_is_not_usable():
    assert description_is_usable("é" * 40) is False


@pytest.mark.parametrize("note", [
    "Details of the plot are not available in this summary.",
    "The rest of the plot is not included.",
    "No further plot details are available.",
    "I don't know more of the story.",
    "A synopsis is not provided.",
])
def test_a_note_about_the_summary_is_left_out(note):
    shown = shown_summary(f"A crew hears a signal. {note}", False)
    assert shown == "A crew hears a signal."


@pytest.mark.parametrize("jacket", [
    "The characters do not know what is happening.",
    "The signal is not available to the crew.",
])
def test_a_sentence_about_the_book_stays(jacket):
    assert shown_summary(jacket, False) == jacket


def test_a_title_one_letter_off_is_close_and_a_different_book_is_not():
    assert title_is_close("terraformer", "Terraformers")
    assert title_is_close("terraformer", "The Terraformers")
    assert title_is_close("terraformer", "Sneak Peek for the Terraformers") is False
    assert title_is_close("terraformer", "Terraform : Up & Running") is False
    assert title_is_close("dead wake", "Dead Wake: The Last Crossing")
    assert title_is_close("blood music", "The Bear and the Nightingale") is False


def test_a_sentence_matches_a_title_it_contains():
    assert title_in_line("the name has terraform in it", "Terraformers")
    assert title_in_line("the name has terraform in it", "The Terraformers")
    assert title_in_line("the name has terraform in it", "Sneak Peek for the Terraformers") is False
    assert title_in_line("it was about a ship sinking", "Terraformers") is False


def test_a_subtitle_is_the_same_book():
    assert same_book("Dead Wake", "Erik Larson", "Dead Wake: The Last Crossing", "Erik Larson")


def test_a_different_book_with_bear_in_the_title_does_not_match():
    assert same_book("Blood Music", "Greg Bear", "The Bear and the Nightingale", "Katherine Arden") is False


def test_a_later_open_library_year_replaces_the_named_book():
    named = CatalogRecord("The Way of Kings", "Brandon Sanderson", 2010, 1000, None, "x" * 40)
    newest = CatalogRecord("Wind and Truth", "Brandon Sanderson", 2024, 1300, None, "y" * 40)
    assert chosen_record(named, newest, asks_for_newest("his newest one")) == newest
    assert keep_record(_Book("The Way of Kings", "Brandon Sanderson"), newest, True)


def test_a_miss_asks_for_more_and_names_no_book():
    assert reply_after_check("That might be some other book.", 1, 0) == ASK_FOR_MORE


def test_a_suggestion_miss_asks_about_the_kind_of_book():
    reply = reply_after_check("Maybe a space romance.", 2, 0, "suggest")
    assert reply == SUGGEST_ASK_FOR_MORE
    assert "title" not in reply


def test_both_subjects_stay_when_the_model_keeps_both():
    hits = [
        CatalogHit("The Terraformers", "Annalee Newitz", 2023, ("Science fiction",), None, None, "/works/OL1W"),
        CatalogHit("Terraform", "Someone", 2010, ("Nonfiction",), None, None, "/works/OL2W"),
    ]
    books = [
        BookOption(title="the terraformers", author="annalee newitz", year=2023, reason="A novel."),
        BookOption(title="Terraform", author="Someone", year=2010, reason="The other one."),
    ]
    assert [hit.title for hit in kept_hits(books, hits)] == ["The Terraformers", "Terraform"]


def test_a_leading_the_is_a_different_title():
    hits = [CatalogHit("Terraformers", "Annalee Newitz", 2023, (), None, None, None)]
    books = [BookOption(title="The Terraformers", author="Annalee Newitz", year=2023, reason="Close.")]
    assert kept_hits(books, hits) == []


def test_a_book_open_library_did_not_return_is_dropped():
    hits = [CatalogHit("The Terraformers", "Annalee Newitz", 2023, (), None, None, None)]
    books = [BookOption(title="Blood Music", author="Greg Bear", year=1985, reason="Remembered.")]
    assert kept_hits(books, hits) == []


def test_a_reply_that_names_a_dropped_book_names_only_the_card():
    reply = reply_for_cards(
        "Here are Dead Wake and The Perfect Storm.",
        ["Dead Wake", "The Perfect Storm"],
        ["Dead Wake"],
    )
    assert reply == "Here is Dead Wake."
    assert "Perfect Storm" not in reply


def test_a_reply_that_already_names_only_the_card_is_kept():
    assert reply_for_cards("That's Dead Wake.", ["Dead Wake", "The Perfect Storm"], ["Dead Wake"]) == (
        "That's Dead Wake."
    )


def test_a_reply_that_counts_more_books_than_cards_names_only_the_card():
    assert reply_for_cards("Here are two books.", ["Dead Wake"], ["Dead Wake"]) == "Here is Dead Wake."


def test_a_partial_match_drops_the_reply_that_named_the_other_book():
    reply = reply_after_check("That might be The Bear and the Nightingale.", 2, 1)
    assert reply == "Here are a few that might fit."
    assert "Nightingale" not in reply
