from app.embeddings import FakeEmbedder
from app.rules.search import (
    close_to_best,
    matches_name,
    name_matches_first,
    passes_threshold,
)


def test_a_related_description_passes_and_an_unrelated_one_does_not():
    embedder = FakeEmbedder()
    query, related, unrelated = embedder.embed([
        "a book about a controlled society",
        "A controlled society assigns people to castes and bans old books.",
        "a recipe for banana bread with walnuts",
    ])
    related_score = sum(left * right for left, right in zip(query, related, strict=True))
    unrelated_score = sum(left * right for left, right in zip(query, unrelated, strict=True))
    assert passes_threshold(related_score)
    assert not passes_threshold(unrelated_score)


def test_a_part_of_the_author_or_title_matches_in_any_case():
    assert matches_name("greg", "Blood Music", "Greg Bear")
    assert matches_name("BLOOD mus", "Blood Music", "Greg Bear")
    assert not matches_name("larson", "Blood Music", "Greg Bear")


def test_a_query_too_short_to_name_a_book_does_not_match_names():
    assert not matches_name("bl", "Blood Music", "Greg Bear")
    assert not matches_name("  ", "Blood Music", "Greg Bear")


def test_name_matches_come_first_and_a_book_is_listed_once():
    assert name_matches_first(["b"], ["a", "b", "c"]) == ["b", "a", "c"]


def test_meaning_matches_fill_up_to_five_but_name_matches_are_all_kept():
    assert name_matches_first(["n"], list("abcdef")) == ["n", "a", "b", "c", "d"]
    names = list("abcdefg")
    assert name_matches_first(names, ["z"]) == names


def test_a_book_far_below_the_best_match_is_not_shown():
    scored = [(0.45, "next"), (0.74, "first"), (0.70, "second")]
    assert close_to_best(scored) == ["first", "second"]


def test_books_under_the_best_match_minimum_are_not_shown_even_when_best():
    assert close_to_best([(0.33, "near miss"), (0.10, "unrelated")]) == []
    assert close_to_best([]) == []


def test_books_close_to_the_best_are_all_shown_best_first():
    assert close_to_best([(0.40, "b"), (0.49, "a")]) == ["a", "b"]


def test_a_book_just_under_the_threshold_shows_when_it_is_near_the_best():
    magic = [(0.393, "The Way of Kings"), (0.364, "The Quantum Thief"), (0.359, "The Seventh Tower"), (0.283, "LOTR")]
    assert close_to_best(magic) == ["The Way of Kings", "The Quantum Thief", "The Seventh Tower"]


def test_a_book_under_the_threshold_and_not_near_the_best_is_not_shown():
    sherlock = [(0.421, "Encyclopedia Brown"), (0.298, "Ancillary Justice")]
    assert close_to_best(sherlock) == ["Encyclopedia Brown"]


def test_a_one_word_search_shows_its_clear_best_book_under_the_threshold():
    society = [(0.349, "Stand on Zanzibar"), (0.256, "The Stars Are Legion")]
    assert close_to_best(society) == ["Stand on Zanzibar"]


def test_a_title_match_does_not_set_the_best_score_for_meaning_matches():
    scored = [(0.80, "The Adventures of Sherlock Holmes"), (0.421, "Encyclopedia Brown")]
    assert close_to_best(scored) == ["The Adventures of Sherlock Holmes"]
    assert close_to_best(scored, ["The Adventures of Sherlock Holmes"]) == ["Encyclopedia Brown"]
