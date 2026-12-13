import pytest

from app.rules.spoilers import (
    NO_SPOILERS,
    NO_SPOILERS_DEFAULT,
    asks_for_spoiler,
    no_spoilers_line,
)


@pytest.mark.parametrize("text", [
    "dies ryland grace die?",
    "does ryland grace die?",
    "Does Rocky survive?",
    "who dies in it",
    "how does it end?",
    "is he alive at the end?",
    "who is the killer?",
    "does it have a happy ending?",
    "what happens to Rocky?",
    "is there a twist?",
])
def test_a_follow_up_about_who_lives_or_how_it_ends_is_a_spoiler_question(text):
    assert asks_for_spoiler(text, member_lines=2)


@pytest.mark.parametrize("text", [
    "thanks, that's it!",
    "what do readers think of it, and how long is it?",
    "what age group is it written for?",
    "is there a book where the dog dies?",
    "no, a different one, the dog dies at the end",
    "I'm looking for a story where everyone dies?",
    "do you have a source for this?",
])
def test_other_follow_ups_go_to_the_finder(text):
    assert not asks_for_spoiler(text, member_lines=2)


def test_the_first_message_is_always_a_request():
    assert not asks_for_spoiler("does the hero die at the end?", member_lines=1)


def test_each_guide_has_its_own_line():
    assert no_spoilers_line("wizard") == NO_SPOILERS["wizard"]
    assert no_spoilers_line("librarian") == NO_SPOILERS["librarian"]
    assert no_spoilers_line(None) == NO_SPOILERS_DEFAULT
    assert all("spoil" in line or "secret" in line for line in [*NO_SPOILERS.values(), NO_SPOILERS_DEFAULT])
