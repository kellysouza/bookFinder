"""How close a stored description has to be before it is shown, and name matches."""


# A controlled-society description scores about 0.43 against that query.
# A banana-bread line scores about 0.27. 0.35 sits between them.
SIMILARITY_THRESHOLD = 0.35

# Fewer letters than this match too many titles ("a", "th"), so they search by meaning only.
NAME_MATCH_MIN_LENGTH = 3

# The most books one shelf search shows, unless more than this match by title or author.
SHELF_SEARCH_LIMIT = 5


def cosine_similarity(left: list[float], right: list[float]) -> float:
    """Return the cosine similarity of two embeddings, from -1 to 1.

    A pair of different lengths, or an empty pair, scores 0.
    """
    if not left or len(left) != len(right):
        return 0.0
    dot = sum(one * other for one, other in zip(left, right, strict=True))
    left_norm = sum(value * value for value in left) ** 0.5
    right_norm = sum(value * value for value in right) ** 0.5
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)


def passes_threshold(score: float) -> bool:
    """Return whether a cosine similarity is high enough to show the passage."""
    return score >= SIMILARITY_THRESHOLD


def matches_name(query: str, title: str, author: str) -> bool:
    """Return whether the query appears in the title or the author, ignoring case."""
    words = query.strip().casefold()
    if len(words) < NAME_MATCH_MIN_LENGTH:
        return False
    return words in title.casefold() or words in author.casefold()


def name_matches_first[Book](by_name: list[Book], by_meaning: list[Book]) -> list[Book]:
    """Return the title and author matches, then the meaning matches not already listed.

    Every title and author match is kept. Meaning matches fill the rest up to the limit.
    """
    combined = by_name + [book for book in by_meaning if book not in by_name]
    return combined[: max(SHELF_SEARCH_LIMIT, len(by_name))]
