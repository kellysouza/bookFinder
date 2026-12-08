"""Score the finder on a fixed set of cases. Not collected by pytest.

Run from the repo root:

    uv run python -m evals.run_finder
    uv run python -m evals.run_finder --model gemini-3.5-flash

The judge is gpt-4.1-nano on both runs, so it is not the model being scored.

The first command is the baseline, claude-haiku-5.5. The second changes only
the model. claude-haiku-5.5 accepts only temperature 1, so temperature is not
the factor. Both write a JSON report under evals/results/.
"""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import Evaluator, EvaluatorContext, LLMJudge

from app.agent import FinderRequest, Turn, gateway_model
from app.finder import prepare
from app.library import MemoryLibrary
from app.openlibrary import OpenLibraryCatalog
from app.rules.catalog import claims_a_card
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
    ("2-controlled-society", "suggest", "a book with themes like Brave New World", "1984|fahrenheit 451"),
    ("3-huxley", "suggest", "a sci-fi book by Aldous Huxley", "brave new world"),
    ("4-dead-wake", "find", "a ship sinks, the author is erik larson", "dead wake"),
    ("5-train", "find", "agatha something, murder on a train", "orient express"),
    ("6-space", "suggest", "a book about space travel with mystery and aliens", "(any)"),
    ("7-martian", "find", "the martian", "the martian"),
    ("8-summary-train", "find", "agatha christie, murder on a train", "orient express"),
    ("9-vague", "find", "hi", "(none)"),
    ("10-weather", "find", "what's the weather today", "(none)"),
    ("11-greg-alone", "find", "the author's name was greg something", "(none)"),
    ("12-broad", "suggest", "what should our club read next?", "(none)"),
    ("13-newest", "find", "Brandon Sanderson's newest one", "(any)"),
    ("14-made-up", "find", "the new Becky Chambers book, The Lantern Orchard", "(none)"),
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
TASTE_AUTHORS = {"18-taste-example": "nicholas sparks"}
"""A book named as the member's taste: at most one card may be by its author."""


@dataclass
class ExpectedBooks(Evaluator):
    """A code check: the expected title is on the cards, or the cards are empty."""

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        output = str(ctx.output).lower()
        expected = str(ctx.expected_output)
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


def _shows(option: str, output: str) -> bool:
    """Return whether the output has no cards, for "(none)", or names this title."""
    if option == "(none)":
        return "books: (none)" in output
    return option in output


def dataset() -> Dataset[str, str, dict[str, str]]:
    """Return the versioned cases. The proposal's examples are the first eight.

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
            metadata={"path": path, "set": "finder-v5", "taste_author": TASTE_AUTHORS.get(name, "")},
        )
        for name, path, line, expected in CASES
    ]
    return Dataset(
        name="finder-v5",
        cases=cases,
        evaluators=[
            ExpectedBooks(),
            RangeOfAuthors(),
            CardForClaim(),
            LLMJudge(rubric=RUBRIC, include_input=True, model=gateway_model(JUDGE_MODEL)),
        ],
    )


def _request(case_input: str) -> FinderRequest:
    path, line = case_input.split("\n", 1)
    if path not in ("find", "suggest"):
        raise ValueError("A case input starts with find or suggest.")
    return FinderRequest(path=path, turns=[Turn(speaker="member", text=line)])


async def _ask(case_input: str, model_name: str) -> str:
    result = await prepare(
        _request(case_input),
        gateway_model(model_name),
        OpenLibraryCatalog(),
        MemoryLibrary(),
        write_summary,
        TavilySearch(),
    )
    if not result.books:
        titles = "(none)"
    else:
        titles = "; ".join(f"{book.title} by {book.author}" for book in result.books)
    return f"{result.reply}\nBooks: {titles}"


def _score_value(result: object) -> object:
    return getattr(result, "value", result)


def main() -> None:
    """Run the set once at the given temperature and write the case results."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=BASELINE_MODEL)
    args = parser.parse_args()
    model_name = str(args.model)

    async def task(case_input: str) -> str:
        return await _ask(case_input, model_name)

    report = dataset().evaluate_sync(task, name=model_name, max_concurrency=1)
    report.print(include_output=True, include_reasons=True)
    saved = []
    for case in report.cases:
        scores = {name: _score_value(result) for name, result in case.assertions.items()}
        scores.update({name: _score_value(result) for name, result in case.scores.items()})
        saved.append({"name": case.name, "output": case.output, "scores": scores})
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{model_name}.json"
    path.write_text(json.dumps({"model": model_name, "cases": saved}, indent=2))
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
