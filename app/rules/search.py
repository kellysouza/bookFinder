"""How close a stored description has to be before it is shown, and name matches."""


# Measured on the gateway's text-embedding-3-small vectors against the live shelf (Dec 8).
# The right book for a described query scored 0.394 to 0.738. Off-topic lines stayed
# under 0.14. 0.38 keeps every right book and drops the 0.34 to 0.35 near misses.
# With the fake embedder, a controlled-society description scores about 0.43 and a
# banana-bread line about 0.27, so the tests still sit on both sides of it.
SIMILARITY_THRESHOLD = 0.38

# A book scoring this far below the best match is not shown. "space opera" scored its two
# space operas 0.74 and 0.70, and the next book 0.45; that book is dropped.
CLOSE_TO_BEST = 0.25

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


def close_to_best[Book](scored: list[tuple[float, Book]]) -> list[Book]:
    """Return the books that pass the threshold and score near the best one, best first."""
    passing = sorted(
        (pair for pair in scored if passes_threshold(pair[0])), key=lambda pair: pair[0], reverse=True
    )
    if not passing:
        return []
    best = passing[0][0]
    return [book for score, book in passing if best - score <= CLOSE_TO_BEST]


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
