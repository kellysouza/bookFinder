from dataclasses import dataclass

from app.rules.books import drop_unusable_books


@dataclass
class Book:
    title: str
    author: str
    reason: str = ""


def test_drops_a_book_with_a_blank_title_or_author():
    books = [Book("  ", "Greg Bear"), Book("Blood Music", ""), Book("Dead Wake", "Erik Larson")]
    assert drop_unusable_books(books) == [Book("Dead Wake", "Erik Larson")]


def test_drops_a_repeat_that_differs_by_case_spacing_or_leading_article():
    books = [Book("The Martian", "Andy Weir"), Book("martian", "andy  weir"), Book("A Martian", "Andy Weir")]
    assert drop_unusable_books(books) == [Book("The Martian", "Andy Weir")]


def test_keeps_the_same_title_by_a_different_author():
    books = [Book("Solaris", "Stanisław Lem"), Book("Solaris", "Someone Else")]
    assert len(drop_unusable_books(books)) == 2


def test_drops_a_book_whose_reason_says_it_does_not_fit():
    books = [
        Book("The Tea Dragon Society", "Kay O'Neill", "Not a space story, so it does not fit; leaving it out."),
        Book("Winter's Orbit", "Everina Maxwell", "A romance between two people stationed on a space station."),
    ]
    assert drop_unusable_books(books) == [books[1]]


def test_keeps_at_most_three_books_in_order():
    books = [Book(f"Book {n}", "Author") for n in range(5)]
    assert [b.title for b in drop_unusable_books(books)] == ["Book 0", "Book 1", "Book 2"]
