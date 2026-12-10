import pytest

from app.rules.series import (
    series_order_backed,
    states_series_order,
    unbacked_series_order,
    without_series_order,
)
from app.rules.web import SearchHit

ORDER_PAGE = SearchHit(
    "The Saga of Seven Suns - Wikipedia",
    "https://en.wikipedia.org/wiki/The_Saga_of_Seven_Suns",
    "Hidden Empire (2002) is the first book in the series.",
)
OTHER_PAGE = SearchHit("Hydrogues", "https://example.com/h", "An alien race in a space opera.")


@pytest.mark.parametrize("text", [
    "The series' first book, A Darkness Forged in Fire, is the place to start.",
    "The second book in Kevin J. Anderson's Saga of Seven Suns is Hidden Empire.",
    "A Forest of Burning Stars is Book 2 of the saga.",
    "Hidden Empire starts the series.",
    "The series begins with Hidden Empire.",
    "There is a sequel.",
])
def test_a_place_in_a_series_is_a_series_order(text):
    assert states_series_order(text)


@pytest.mark.parametrize("text", [
    "Kevin J. Anderson's The Saga of Seven Suns fits: a war with the hydrogues.",
    "That's Hidden Empire, about a war with an alien empire.",
    "The series has six books, and Tal falls from the tower.",
    "It was her first novel, and it won the Hugo.",
    "It would be a great next book for your club.",
    "The first book I'd try is Hidden Empire.",
    "Hidden Empire is the second novel by Kevin J. Anderson I'd suggest. The series is long.",
])
def test_a_plain_fact_about_a_book_is_not_a_series_order(text):
    assert not states_series_order(text)


def test_only_a_page_from_this_turn_backs_a_series_order():
    assert series_order_backed([OTHER_PAGE, ORDER_PAGE])
    assert not series_order_backed([OTHER_PAGE])
    assert not series_order_backed([])


def test_a_remembered_series_order_is_unbacked():
    said = ["The first book in the series is A Darkness Forged in Fire.", "A war with the hydrogues."]
    assert unbacked_series_order(said, [OTHER_PAGE])
    assert not unbacked_series_order(said, [ORDER_PAGE])
    assert not unbacked_series_order(["A war with the hydrogues."], [])


def test_the_series_order_sentences_are_removed_and_the_rest_kept():
    reply = "Thanks for catching that. The first book of the saga is A Darkness Forged in Fire. Here is Hidden Empire."
    assert without_series_order(reply) == "Thanks for catching that. Here is Hidden Empire."
