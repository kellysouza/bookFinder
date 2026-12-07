from app.rules.nomination import (
    CLOSED_MEETING,
    MISSING_RECORD,
    rejection_message,
    save_is_rejected,
)
from app.rules.progress import found_options, searching_for


def test_searching_for_names_the_phrase():
    assert searching_for("YA space romance") == "Searching for YA space romance"
    assert searching_for("  space opera\nset on Mars  ") == "Searching for space opera set on Mars"


def test_found_options_names_one_book_and_several():
    assert found_options(1) == "Found 1 option. Looking up the details."
    assert found_options(3) == "Found 3 options. Looking up the details."


def test_save_is_rejected_when_the_meeting_is_not_accepting_nominations():
    assert save_is_rejected(meeting_is_accepting_nominations=False)


def test_save_is_allowed_when_the_meeting_is_accepting_nominations():
    assert not save_is_rejected(meeting_is_accepting_nominations=True)


def test_a_blank_title_is_rejected_and_names_the_missing_record():
    assert rejection_message(True, "  ", "Erik Larson") == MISSING_RECORD


def test_a_closed_meeting_is_rejected_with_the_meeting_message():
    assert rejection_message(False, "Dead Wake", "Erik Larson") == CLOSED_MEETING


def test_an_open_meeting_with_a_title_and_author_may_be_saved():
    assert rejection_message(True, "Dead Wake", "Erik Larson") is None
