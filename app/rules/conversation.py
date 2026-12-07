"""The limits on a conversation with the book finder."""

import os

MAX_MEMBER_LINES = 30
MAX_MEMBER_LINE_CHARS = 500
MAX_FINDER_REPLY_CHARS = 2000
MAX_HARNESS_REPLY_CHARS = 400
MAX_REASON_CHARS = 200
MAX_BOOKS = 3
DEFAULT_SEARCH_STEPS = 5


def search_step_limit() -> int:
    """Return how many searches one message may make.

    SEARCH_STEP_LIMIT overrides the default. A missing, non-integer, or non-positive value stays at five.
    """
    raw = os.environ.get("SEARCH_STEP_LIMIT", "")
    try:
        limit = int(raw)
    except ValueError:
        return DEFAULT_SEARCH_STEPS
    if limit < 1:
        return DEFAULT_SEARCH_STEPS
    return limit
