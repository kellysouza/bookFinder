from app.rules.conversation import (
    MAX_BOOKS,
    MAX_FINDER_REPLY_CHARS,
    MAX_MEMBER_LINE_CHARS,
    MAX_MEMBER_LINES,
    search_step_limit,
)


def test_a_conversation_has_at_most_30_member_lines():
    assert MAX_MEMBER_LINES == 30


def test_a_member_line_has_at_most_500_characters():
    assert MAX_MEMBER_LINE_CHARS == 500


def test_a_finder_reply_sent_back_has_at_most_2000_characters():
    assert MAX_FINDER_REPLY_CHARS == 2000


def test_the_finder_shows_at_most_3_books():
    assert MAX_BOOKS == 3


def test_the_search_step_limit_defaults_to_five(monkeypatch):
    monkeypatch.delenv("SEARCH_STEP_LIMIT", raising=False)
    assert search_step_limit() == 5


def test_the_search_step_limit_reads_a_positive_integer(monkeypatch):
    monkeypatch.setenv("SEARCH_STEP_LIMIT", "2")
    assert search_step_limit() == 2


def test_a_bad_search_step_limit_stays_at_five(monkeypatch):
    monkeypatch.setenv("SEARCH_STEP_LIMIT", "0")
    assert search_step_limit() == 5
