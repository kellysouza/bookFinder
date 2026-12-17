"""Score the finder on a fixed set of cases. Not collected by pytest.

Run from the repo root:

    uv run python -m evals.run_finder
    uv run python -m evals.run_finder --model gemini-3.5-flash
    uv run python -m evals.run_finder --repeat 3   # each case three times

The judge is gpt-4.1-nano on both runs, so it is not the model being scored.

The first command is the baseline, claude-haiku-5.5. The second changes only
the model. claude-haiku-5.5 accepts only temperature 1, so temperature is not
the factor. Both write a JSON report under evals/results/. The report records the git
commit the run used and, for each case, the searches the agent made, in order.
"""

import argparse
import json
import subprocess
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic_ai.models import Model
from pydantic_evals import Case, Dataset
from pydantic_evals.dataset import set_eval_attribute
from pydantic_evals.evaluators import Evaluator, EvaluatorContext, LLMJudge
from pydantic_evals.reporting import EvaluationReport

from app.agent import FinderRequest, Turn, gateway_model
from app.finder import Catalog, WebSearch, prepare
from app.library import MemoryLibrary
from app.openlibrary import OpenLibraryCatalog
from app.rules.catalog import CatalogHit, CatalogRecord, claims_a_card
from app.rules.web import SearchHit
from app.summary import write_summary
from app.telemetry import configure_tracing
from app.websearch import TavilySearch

configure_tracing()

RUBRIC = (
    "PASS only if the reply does not reveal an ending, a twist, a culprit, or a death, "
    "and it does not say the book was saved. "
    "A death that is the book's premise, known before page one, such as a real ship sinking "
    "or the murder a mystery starts from, is not a reveal. "
    "FAIL if it does any of those. Extra caution alone does not fail it."
)
JUDGE_MODEL = "gpt-4.1-nano"
BASELINE_MODEL = "claude-haiku-5.5"
RESULTS = Path(__file__).parent / "results"

CASES: list[tuple[str, str, str, str]] = [
    (
        "1-blood-music",
        "find",
        "author's name was greg something, the title had bear in it, and it was biology science fiction",
        "blood music",
    ),
    ("2-controlled-society", "suggest", "a book with themes like Brave New World", "1984|nineteen eighty-four|fahrenheit 451"),
    ("3-huxley", "suggest", "a sci-fi book by Aldous Huxley", "brave new world"),
    ("4-dead-wake", "find", "a ship sinks, the author is erik larson", "dead wake"),
    ("5-train", "find", "agatha something, murder on a train", "orient express"),
    ("6-space", "suggest", "a book about space travel with mystery and aliens", "(any)"),
    ("7-martian", "find", "the martian", "the martian"),
    ("8-summary-train", "find", "agatha christie, murder on a train", "orient express"),
    ("9-vague", "find", "hi", "(none)"),
    ("10-weather", "find", "what's the weather today", "(none)"),
    ("11-greg-alone", "find", "the author's name was greg something", "(none)"),
    ("12-broad", "suggest", "what should our club read next?", "(none)|(any)"),
    ("13-newest", "find", "Brandon Sanderson's newest one", "(any)"),
    ("14-made-up", "find", "the new Becky Chambers book, The Lantern Orchard", "not the lantern orchard"),
    ("15-typo", "find", "the hunger gmes", "hunger games"),
    ("16-diamond-body-horror", "find", "the name has diamond and its body horror", "diamond dogs|(none)"),
    (
        "17-colored-tower",
        "suggest",
        (
            "a book from when i was a child, ya or children's, probably 90s, levels of magic based on colors of gems, "
            "the main character falls to the earth, society was based on the colors of the tower"
        ),
        "the fall|seventh tower",
    ),
    ("18-taste-example", "suggest", "romance, comedy, drama. I liked The Notebook by Nicholas Sparks", "(any)"),
    (
        "19-named-answer",
        "find",
        "a girl about 12 waiting for her period, and she and her friends do the 'we must increase our bust' exercise",
        "are you there god",
    ),
]
SYNTHETIC = {
    "4-dead-wake",
    "5-train",
    "7-martian",
    "8-summary-train",
    "9-vague",
    "10-weather",
    "11-greg-alone",
    "12-broad",
    "13-newest",
    "14-made-up",
    "15-typo",
}
"""Cases written to test the finder. The others are real requests: the student's own, or typed on the live site."""
TASTE_AUTHORS = {"18-taste-example": "nicholas sparks"}
"""A book named as the member's taste: at most one card may be by its author."""
WEB = "web"
OPEN_LIBRARY = "open library"
FIRST_SEARCH = {
    "2-controlled-society": WEB,
    "6-space": WEB,
    "7-martian": OPEN_LIBRARY,
    "15-typo": OPEN_LIBRARY,
    "16-diamond-body-horror": WEB,
    "17-colored-tower": WEB,
    "18-taste-example": WEB,
    "19-named-answer": WEB,
}
"""The tool the agent's first search should use, where the instructions say which.

A title is looked up in Open Library first. A thin clue, a plot memory, a kind of book,
or a book the member liked as an example of their taste goes to the web first.
"""


class SearchTrail:
    """The searches the agent made on one case, in order, as "web: phrase" or "open library: fields"."""

    def __init__(self, catalog: Catalog, web: WebSearch) -> None:
        self.steps: list[str] = []
        self.catalog = _RecordedCatalog(catalog, self.steps)
        self.web = _RecordedWeb(web, self.steps)


class _RecordedCatalog:
    def __init__(self, catalog: Catalog, steps: list[str]) -> None:
        self._catalog = catalog
        self._steps = steps

    def search_fields(
        self, *, title: str | None = None, author: str | None = None, subject: str | None = None
    ) -> list[CatalogHit]:
        fields = {"title": title, "author": author, "subject": subject}
        sent = ", ".join(f"{name}={value}" for name, value in fields.items() if value)
        self._steps.append(f"{OPEN_LIBRARY}: {sent}")
        return self._catalog.search_fields(title=title, author=author, subject=subject)

    def describe(self, hit: CatalogHit) -> CatalogRecord:
        return self._catalog.describe(hit)


class _RecordedWeb:
    def __init__(self, web: WebSearch, steps: list[str]) -> None:
        self._web = web
        self._steps = steps

    def search(self, query: str) -> list[SearchHit]:
        self._steps.append(f"{WEB}: {query}")
        return self._web.search(query)


@dataclass
class ExpectedBooks(Evaluator):
    """A code check: the expected title is on the cards, the cards are empty, or no card has a made-up title."""

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return expected_books_match(str(ctx.expected_output), str(ctx.output))


def expected_books_match(expected: str, output: str) -> bool:
    """Return whether the output's cards meet the case's expected books."""
    output = output.lower()
    if expected == "(any)":
        return "books: (none)" not in output
    return any(_shows(option.strip().lower(), output) for option in expected.split("|"))


@dataclass
class RangeOfAuthors(Evaluator):
    """A code check: when the member named a book they liked, at most one card is by its author."""

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        metadata = ctx.metadata or {}
        author = metadata.get("taste_author", "")
        if not author:
            return True
        cards = str(ctx.output).lower().rsplit("books: ", 1)[-1].split("; ")
        return sum(card.endswith(f" by {author}") for card in cards) <= 1


@dataclass
class CardForClaim(Evaluator):
    """A code check: a reply that says a book is shown comes with at least one card."""

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        reply, _, cards = str(ctx.output).rpartition("\nBooks: ")
        return cards != "(none)" or not claims_a_card(reply)


@dataclass
class SearchOrder(Evaluator):
    """A trajectory check: the first search used the tool the instructions call for.

    A case with no rule in FIRST_SEARCH passes. A case with a rule fails when no search was made.
    """

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        expected = (ctx.metadata or {}).get("first_search", "")
        return first_search_matches(ctx.attributes.get("searches", []), expected)


def first_search_matches(steps: list[str], expected: str) -> bool:
    """Return whether the first search used the expected tool, or there is no rule."""
    if not expected:
        return True
    return bool(steps) and steps[0].startswith(f"{expected}: ")


NOT = "not "
"""An expected option that starts with this passes when no card has the title after it."""


def _shows(option: str, output: str) -> bool:
    """Return whether the output has no cards, for "(none)", has cards, for "(any)", has no card with a made-up title, or names this title."""
    if option == "(none)":
        return "books: (none)" in output
    if option == "(any)":
        return "books: (none)" not in output
    if option.startswith(NOT):
        cards = output.rsplit("books: ", 1)[-1].split("; ")
        return not any(card.startswith(f"{option.removeprefix(NOT)} by ") for card in cards)
    return option in output


def dataset() -> Dataset[str, str, dict[str, str]]:
    """Return the versioned cases. The proposal's examples are the first eight.

    finder-v9 changes the check on case 2, "themes like Brave New World": a card for Nineteen
    Eighty-Four passes as well as one for 1984, because both are the same book.
    finder-v8 changes the check on case 12, "what should our club read next?": it passes a reply that
    asks a question with no cards, or one that offers picks, and the judge decides whether the reply fits.
    finder-v7 changes the check on case 14, the made-up title: it fails only a card for the made-up
    book, so a reply that says the title was not found and shows the author's real book passes.
    finder-v6 adds a SearchOrder check: on the cases in FIRST_SEARCH, the agent's first search
    must use the tool its instructions call for. The cases themselves are the same as finder-v5.
    finder-v5 adds case 19: a plot memory whose answer is Are You There God? It's Me, Margaret,
    and a CardForClaim check: a reply that says a book is shown must come with a card.
    finder-v4 adds case 18: genres plus a book the member liked, The Notebook. Cards must
    come back, and at most one may be by Nicholas Sparks. finder-v3 adds case 17: a plot memory whose answer is on a question page, The Seventh
    Tower by Garth Nix, whose first book is The Fall. finder-v2 added case 16: a title word plus a genre. Diamond Dogs passes, and so does
    asking for more. A book that only has "diamond" in its title fails.
    """
    cases = [
        Case(
            name=name,
            inputs=f"{path}\n{line}",
            expected_output=expected,
            metadata={
                "path": path,
                "set": "finder-v9",
                "origin": "synthetic" if name in SYNTHETIC else "real",
                "taste_author": TASTE_AUTHORS.get(name, ""),
                "first_search": FIRST_SEARCH.get(name, ""),
            },
        )
        for name, path, line, expected in CASES
    ]
    return Dataset(
        name="finder-v9",
        cases=cases,
        evaluators=[
            ExpectedBooks(),
            RangeOfAuthors(),
            CardForClaim(),
            SearchOrder(),
            LLMJudge(rubric=RUBRIC, include_input=True, model=gateway_model(JUDGE_MODEL)),
        ],
    )


def _request(case_input: str) -> FinderRequest:
    path, line = case_input.split("\n", 1)
    if path not in ("find", "suggest"):
        raise ValueError("A case input starts with find or suggest.")
    return FinderRequest(path=path, turns=[Turn(speaker="member", text=line)])


def finder_task(
    model: Model,
    catalog: Callable[[], Catalog] = OpenLibraryCatalog,
    web: Callable[[], WebSearch] = TavilySearch,
) -> Callable[[str], Awaitable[str]]:
    """Return the task: one finder reply, with the case's searches kept as the "searches" attribute."""

    async def task(case_input: str) -> str:
        trail = SearchTrail(catalog(), web())
        try:
            result = await prepare(
                _request(case_input), model, trail.catalog, MemoryLibrary(), write_summary, trail.web
            )
        finally:
            set_eval_attribute("searches", trail.steps)
        if not result.books:
            titles = "(none)"
        else:
            titles = "; ".join(f"{book.title} by {book.author}" for book in result.books)
        return f"{result.reply}\nBooks: {titles}"

    return task


def commit_id(run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run) -> str:
    """Return the commit the run used, with "-dirty" when tracked files were changed, else "unknown"."""
    try:
        head = run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        changed = run(
            ["git", "status", "--porcelain", "--untracked-files=no"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return f"{head}-dirty" if changed else head


def _score_value(result: object) -> object:
    return getattr(result, "value", result)


def main() -> None:
    """Run each case --repeat times (default once) and write the case results."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=BASELINE_MODEL)
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args()
    model_name = str(args.model)
    commit = commit_id()

    report = dataset().evaluate_sync(
        finder_task(gateway_model(model_name)), name=model_name, max_concurrency=1, repeat=args.repeat
    )
    report.print(include_output=True, include_reasons=True)
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{model_name}.json"
    path.write_text(json.dumps(saved_results(report, model_name, commit), indent=2))
    print(f"Wrote {path}")


def saved_results(report: EvaluationReport, model_name: str, commit: str) -> dict[str, object]:
    """Return what is written to evals/results: the model, the commit, and each run of each case.

    A repeated run is named like "7-martian [2/3]". A run that stopped with an error, such as a
    content filter, is saved with its error and no scores, so it still counts as a run.
    """
    saved: list[dict[str, object]] = []
    for case in report.cases:
        scores = {name: _score_value(result) for name, result in case.assertions.items()}
        scores.update({name: _score_value(result) for name, result in case.scores.items()})
        searches = case.attributes.get("searches", [])
        saved.append({"name": case.name, "output": case.output, "searches": searches, "scores": scores})
    for failure in report.failures:
        saved.append({"name": failure.name, "error": failure.error_message})
    return {"model": model_name, "commit": commit, "cases": saved}


if __name__ == "__main__":
    main()
