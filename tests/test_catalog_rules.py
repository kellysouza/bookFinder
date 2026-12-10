import pytest

from app.agent import BookOption
from app.rules.catalog import (
    CatalogHit,
    claims_a_card,
    description_is_usable,
    kept_hits,
    off_the_shelf,
    open_library_url,
    reply_for_cards,
    reply_without_cards,
    same_book,
    shown_summary,
    summary_source_name,
    unbacked_card_claim,
    uncarded_titles,
    web_page_site,
    web_page_url,
    without_card_claims,
)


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


def test_a_subtitle_is_the_same_book():
    assert same_book("Dead Wake", "Erik Larson", "Dead Wake: The Last Crossing", "Erik Larson")


def test_a_different_book_with_bear_in_the_title_does_not_match():
    assert same_book("Blood Music", "Greg Bear", "The Bear and the Nightingale", "Katherine Arden") is False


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


def test_a_title_with_the_subtitle_added_keeps_the_record():
    hits = [CatalogHit("Dead Wake", "Erik Larson", 2015, (), None, None, None)]
    books = [BookOption(
        title="Dead Wake: The Last Crossing of the Lusitania", author="Erik Larson", year=2015, reason="Fits."
    )]
    assert [hit.title for hit in kept_hits(books, hits)] == ["Dead Wake"]
def test_an_author_without_the_middle_initial_keeps_the_record():
    hits = [CatalogHit("The Adventures of Amina Al-Sirafi", "Shannon A. Chakraborty", 2023, (), None, None, None)]
    books = [BookOption(
        title="The Adventures of Amina al-Sirafi", author="Shannon Chakraborty", year=2023, reason="Pirates."
    )]
    assert [hit.title for hit in kept_hits(books, hits)] == ["The Adventures of Amina Al-Sirafi"]


def test_initials_without_spaces_keep_the_record():
    hits = [CatalogHit("The Fifth Season", "N. K. Jemisin", 2015, (), None, None, None)]
    books = [BookOption(title="The Fifth Season", author="N.K. Jemisin", year=2015, reason="Fits.")]
    assert [hit.title for hit in kept_hits(books, hits)] == ["The Fifth Season"]


def test_an_author_without_accents_keeps_the_record():
    hits = [CatalogHit("Tinker Tailor Soldier Spy", "John le Carré", 1974, (), None, None, None)]
    books = [BookOption(title="Tinker Tailor Soldier Spy", author="John le Carre", year=1974, reason="Spies.")]
    assert [hit.title for hit in kept_hits(books, hits)] == ["Tinker Tailor Soldier Spy"]


def test_a_different_author_with_the_same_title_is_dropped():
    hits = [CatalogHit("The Terraformers", "Annalee Newitz", 2023, (), None, None, None)]
    books = [BookOption(title="The Terraformers", author="Greg Bear", year=2023, reason="Wrong author.")]
    assert kept_hits(books, hits) == []


def test_a_work_key_becomes_the_open_library_page():
    assert open_library_url("/works/OL27448W") == "https://openlibrary.org/works/OL27448W"


@pytest.mark.parametrize("key", [None, "", "/books/OL1M", "/works/OL1W/../x", "https://evil.example/works/OL1W"])
def test_anything_but_a_work_key_has_no_link(key):
    assert open_library_url(key) is None


def test_the_summary_label_says_where_the_summary_came_from():
    assert summary_source_name("open_library") == "Summary rewritten from the Open Library description."
    assert summary_source_name("model") == "Summary written by AI, with no source to check it against."


def test_a_turn_with_no_card_keeps_the_reply_only_when_no_book_was_named():
    assert reply_without_cards("It came from a forum post.", [], "Ask.") == "It came from a forum post."
    assert reply_without_cards("Try Wolf Tower.", ["Wolf Tower"], "Ask.") == "Ask."
    assert reply_without_cards("  ", [], "Ask.") == "Ask."


def test_a_web_page_link_needs_http_or_https_and_a_host():
    page = "https://scifi.stackexchange.com/questions/263843/tiered-magic"
    assert web_page_url(page) == page
    assert web_page_site("https://www.goodreads.com/book/show/1") == "goodreads.com"
    assert web_page_url("javascript:alert(1)") is None
    assert web_page_url("/relative/path") is None
    assert web_page_url(None) is None


def test_a_fact_about_a_series_is_not_a_count_of_cards():
    reply = "That sounds like The Fall by Garth Nix. The series has six books, and Tal falls from the tower."
    assert reply_for_cards(reply, ["The Fall"], ["The Fall"]) == reply
    assert reply_for_cards("I found three books that fit.", ["The Fall"], ["The Fall"]) == "Here is The Fall."


MARGARET = "Are You There God? It's Me, Margaret"
SHOWN_ABOVE = f"That settles it: it's Judy Blume's {MARGARET}. The 1970 original is shown above."


def test_a_reply_that_says_a_book_is_shown_above_claims_a_card():
    assert claims_a_card(SHOWN_ABOVE) is True
    assert claims_a_card("Is that the one you meant?") is False


def test_a_claim_with_no_card_and_no_shown_book_is_unbacked():
    assert unbacked_card_claim(SHOWN_ABOVE, [], []) is True


def test_a_claim_is_backed_by_a_card_this_turn():
    assert unbacked_card_claim(SHOWN_ABOVE, [MARGARET], []) is False


def test_a_claim_about_a_book_already_on_the_page_is_backed():
    assert unbacked_card_claim(SHOWN_ABOVE, [], [MARGARET]) is False


def test_removing_the_claim_keeps_the_rest_of_the_reply():
    assert without_card_claims(SHOWN_ABOVE) == f"That settles it: it's Judy Blume's {MARGARET}."


def test_a_returned_title_named_in_the_reply_without_a_card_is_found():
    reply = f"I couldn't find it yet. {MARGARET} is about a girl almost 12, though it has no aerobics."
    assert uncarded_titles(reply, [MARGARET, "Deenie"], []) == [MARGARET]


def test_a_returned_title_that_is_a_card_is_not_reported():
    assert uncarded_titles(SHOWN_ABOVE, [MARGARET], [MARGARET]) == []


def test_a_short_common_title_is_not_counted_as_named():
    assert uncarded_titles("It is the one you meant.", ["It"], []) == []


def test_a_reply_naming_the_card_by_the_models_shorter_title_is_kept():
    reply = "You're right, I had that wrong. Hidden Empire comes first in the series."
    assert reply_for_cards(reply, ["Hidden Empire"], ["Hidden Empires"]) == reply


def test_a_shelf_book_is_not_counted_as_a_dropped_book():
    assert off_the_shelf(["Dead Wake", "the sparrow"], ["The Sparrow"]) == ["Dead Wake"]
    assert off_the_shelf(["Dead Wake"], []) == ["Dead Wake"]
