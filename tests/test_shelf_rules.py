from app.rules.shelf import looks_up_the_shelf


def test_only_the_first_message_of_a_search_looks_up_the_shelf():
    assert looks_up_the_shelf(member_lines=1, books_shown=0)
    assert not looks_up_the_shelf(member_lines=2, books_shown=0)
    assert not looks_up_the_shelf(member_lines=2, books_shown=1)
    assert not looks_up_the_shelf(member_lines=1, books_shown=1)
