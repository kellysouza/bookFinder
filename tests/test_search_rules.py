from app.embeddings import FakeEmbedder
from app.rules.search import matches_name, name_matches_first, passes_threshold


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
