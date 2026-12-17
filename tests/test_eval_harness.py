"""The eval harness records the commit and the searches the agent made. No real model is called."""

import subprocess
from collections.abc import Iterator

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import override_allow_model_requests
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_evals import Case, Dataset

from app.rules.catalog import CatalogHit, CatalogRecord
from app.rules.web import SearchHit
from evals.run_finder import (
    CASES,
    FIRST_SEARCH,
    OPEN_LIBRARY,
    WEB,
    SearchOrder,
    commit_id,
    expected_books_match,
    finder_task,
    first_search_matches,
    saved_results,
)


@pytest.fixture(autouse=True)
def no_real_model() -> Iterator[None]:
    with override_allow_model_requests(False):
        yield


class _Catalog:
    def search_fields(
        self, *, title: str | None = None, author: str | None = None, subject: str | None = None
    ) -> list[CatalogHit]:
        return []

    def describe(self, hit: CatalogHit) -> CatalogRecord:
        raise AssertionError("No card is shown, so nothing is described.")


class _Web:
    def search(self, query: str) -> list[SearchHit]:
        return []


def _web_then_catalog_then_answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    """Search the web, then Open Library, then answer with no books."""
    returns = sum(
        getattr(part, "part_kind", "") == "tool-return" for message in messages for part in message.parts
    )
    if returns == 0:
        return ModelResponse(parts=[ToolCallPart("search_web", {"query": "diamond body horror novel"})])
    if returns == 1:
        return ModelResponse(parts=[ToolCallPart(
            "search_open_library", {"title": "Diamond Dogs", "author": "Alastair Reynolds"}
        )])
    answer = {"reply": "Can you tell me more about it?", "books": []}
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, answer)])


def _run(first_search: str, repeat: int = 1):
    dataset = Dataset[str, str, dict[str, str]](
        name="harness-test",
        cases=[Case(
            name="16-diamond-body-horror",
            inputs="find\nthe name has diamond and its body horror",
            expected_output="diamond dogs|(none)",
            metadata={"first_search": first_search},
        )],
        evaluators=[SearchOrder()],
    )
    task = finder_task(FunctionModel(_web_then_catalog_then_answer), _Catalog, _Web)
    return dataset.evaluate_sync(task, progress=False, repeat=repeat)


def test_the_searches_are_kept_in_order_and_saved_with_the_commit():
    report = _run(WEB)
    case = report.cases[0]
    assert case.attributes["searches"] == [
        "web: diamond body horror novel",
        "open library: title=Diamond Dogs, author=Alastair Reynolds",
    ]
    saved = saved_results(report, "test-model", "abc123")
    assert saved["commit"] == "abc123"
    assert saved["cases"] == [{
        "name": "16-diamond-body-horror",
        "output": "Can you tell me more about it?\nBooks: (none)",
        "searches": case.attributes["searches"],
        "scores": {"SearchOrder": True},
    }]


def test_the_brave_new_world_case_passes_either_spelling_of_1984():
    expected = {name: books for name, _, _, books in CASES}["2-controlled-society"]
    assert expected_books_match(expected, "Try these.\nBooks: 1984 by George Orwell")
    assert expected_books_match(expected, "Try these.\nBooks: Nineteen Eighty-Four by George Orwell")
    assert not expected_books_match(expected, "Try these.\nBooks: We by Yevgeny Zamyatin")


def test_the_broad_case_passes_picks_or_a_question():
    expected = {name: books for name, _, _, books in CASES}["12-broad"]
    assert expected_books_match(expected, "Here are three picks.\nBooks: Hamnet by Maggie O'Farrell")
    assert expected_books_match(expected, "What does your club enjoy?\nBooks: (none)")


def test_a_repeated_run_saves_each_run_and_a_run_that_errors():
    saved = saved_results(_run(WEB, repeat=2), "test-model", "abc123")
    assert [case["name"] for case in saved["cases"]] == [
        "16-diamond-body-horror [1/2]",
        "16-diamond-body-horror [2/2]",
    ]

    def refuse(case_input: str) -> str:
        raise RuntimeError("content filter")

    dataset = Dataset[str, str, dict[str, str]](name="harness-test", cases=[Case(name="19-period", inputs="find\nx")])
    errored = saved_results(dataset.evaluate_sync(refuse, progress=False), "test-model", "abc123")
    assert errored["cases"] == [{"name": "19-period", "error": "RuntimeError: content filter"}]


def test_the_search_order_check_fails_when_the_first_search_used_the_other_tool():
    assert _run(OPEN_LIBRARY).cases[0].assertions["SearchOrder"].value is False


def test_the_search_order_check_passes_a_case_with_no_rule_and_fails_one_with_no_search():
    assert first_search_matches([], "")
    assert not first_search_matches([], WEB)
    assert first_search_matches(["open library: title=The Martian"], OPEN_LIBRARY)


def test_a_title_goes_to_open_library_first_and_a_thin_clue_to_the_web():
    assert FIRST_SEARCH["7-martian"] == OPEN_LIBRARY
    assert FIRST_SEARCH["17-colored-tower"] == WEB
    assert "9-vague" not in FIRST_SEARCH


def _git(head: str, changed: str):
    def run(args: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        out = head if args[1] == "rev-parse" else changed
        return subprocess.CompletedProcess(args, 0, stdout=out + "\n")

    return run


def test_the_commit_is_marked_dirty_when_tracked_files_changed():
    assert commit_id(_git("e8a5f0d", "")) == "e8a5f0d"
    assert commit_id(_git("e8a5f0d", " M app/agent.py")) == "e8a5f0d-dirty"


def test_the_commit_is_unknown_without_git():
    def missing(args: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError("git")

    assert commit_id(missing) == "unknown"


def test_a_made_up_title_fails_only_when_a_card_has_that_title():
    expected = "not the lantern orchard"
    real_book = "I couldn't find The Lantern Orchard.\nBooks: As You Wake, Break the Shell by Becky Chambers"
    no_card = "I couldn't find The Lantern Orchard.\nBooks: (none)"
    false_card = "Here it is.\nBooks: The Lantern Orchard by Becky Chambers"
    assert expected_books_match(expected, real_book)
    assert expected_books_match(expected, no_card)
    assert not expected_books_match(expected, false_card)
