from app.rules.nomination import (
    CLOSED_MEETING,
    MISSING_DESCRIPTION,
    MISSING_RECORD,
    rejection_message,
    save_is_rejected,
)
from app.rules.progress import found_options, searching_for
from app.rules.web import MAX_PAGE_TEXT_CHARS, page_excerpt


def test_searching_for_names_the_phrase():
    assert searching_for("YA space romance") == "Searching for YA space romance"
    assert searching_for("  space opera\nset on Mars  ") == "Searching for space opera set on Mars"


def test_found_options_names_one_book_and_several():
    assert found_options(1) == "The cauldron reveals 1 book. Consulting the archives."
    assert found_options(3) == "The cauldron reveals 3 books. Consulting the archives."


def test_save_is_rejected_when_the_meeting_is_not_accepting_nominations():
    assert save_is_rejected(meeting_is_accepting_nominations=False)


def test_save_is_allowed_when_the_meeting_is_accepting_nominations():
    assert not save_is_rejected(meeting_is_accepting_nominations=True)


def test_a_blank_title_is_rejected_and_names_the_missing_record():
    assert rejection_message(True, "  ", "Erik Larson", "Read it.") == MISSING_RECORD


def test_a_closed_meeting_is_rejected_with_the_meeting_message():
    assert rejection_message(False, "Dead Wake", "Erik Larson", "Read it.") == CLOSED_MEETING


def test_an_open_meeting_with_a_title_and_author_may_be_saved():
    assert rejection_message(True, "Dead Wake", "Erik Larson", "Read it.") is None


def test_a_page_excerpt_drops_menu_lines_and_keeps_the_answers():
    text = "Sign up\nSkip to main content\n" + "A question about a tower with seven colored levels.\n" * 2
    text += "This could also be Garth Nix's The Seventh Tower series, six books.\n"
    excerpt = page_excerpt(text)
    assert "Sign up" not in excerpt
    assert "The Seventh Tower" in excerpt
    assert len(page_excerpt("a long line of page prose here, more than forty.\n" * 200)) == MAX_PAGE_TEXT_CHARS


def test_a_blank_description_is_rejected():
    assert rejection_message(True, "Dead Wake", "Erik Larson", "   ") == MISSING_DESCRIPTION
