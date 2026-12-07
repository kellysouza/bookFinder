# Search harness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The model searches Open Library and the web itself, up to five times, and the page shows only the records from this turn that the model kept.

**Architecture:** `OpenLibraryCatalog.search_fields` returns up to ten hits with subjects and does not filter by title closeness. A Pydantic AI agent with those hits as tools decides which books fit. `prepare` drops a final book that was not in this turn's hits, then summarizes the rest. The trace logs the member line, each call, and the books kept.

**Tech Stack:** FastAPI, Pydantic AI `Agent` and `UsageLimits`, Open Library search, Tavily, Logfire, pytest with `TestModel`.

**Spec:** `docs/superpowers/specs/2026-12-06-search-harness-design.md`

## Global Constraints

- The finder is for any book. A subject counts only when the member gave it. No code classifies genre.
- The tool-call limit starts at 5. `SEARCH_STEP_LIMIT` overrides it. A non-integer or a value below 1 uses 5.
- A card is an Open Library record returned this turn whose title and author match a book the model kept, compared case-insensitively. "The Terraformers" does not match "Terraformers".
- At most three cards. Books already on the page stay off the new list.
- When at least one card is kept, the reply names only those cards. A reply that names another book is replaced by one that names the cards. When none are kept, find uses `ASK_FOR_MORE` and suggest uses `SUGGEST_ASK_FOR_MORE`.
- When the search limit is reached, records already returned are still shown, at most three.
- Tests use `TestModel` and fakes, with `override_allow_model_requests(False)`. They do not call a live model, Tavily, or Open Library. One limit test uses a local `Model` that only emits tool calls, because `TestModel` cannot request the same tool six times.
- Each tool call stores a search row with the words sent and an outcome of `books came back`, `nothing matched`, `down`, or `rate-limiting`.
- The member-facing status line may say `Searching for` plus the words sent. It does not name Open Library, Tavily, or the model.
- Work on branch `search-harness` cut from `origin/main`. Do not commit to `main`.
- In the same change, edit `docs/proposal.md`: the find paragraph in Sample input set, the numbered flow, the Search bullet, and the newest-book paragraph. They say the model searches with the tools, judges the hits, and a card is an Open Library record from this turn that the model kept.
- Do not rerun `evals/run_finder.py`. Point it at this agent.

## Review Focus

- A member who says only "terraform" can be shown the non-fiction record. The code must not drop it for its subject. Task 3.
- A final title Open Library did not return this turn is not a card, and the reply asks for more. Task 3 and Task 4.
- The sixth search does not call Open Library or the web. A book found on an earlier search is still shown. Task 4.
- Open Library being down is a failed tool result the model can continue from, and the stored outcome is `down`. Task 4.
- A title match ignores case and does not ignore a leading "The" or "A". Task 3.

---

### Task 1: Search step limit

**Files:**
- Modify: `app/rules/conversation.py`
- Test: `tests/test_conversation_rules.py`

**Interfaces:**
- Consumes: nothing
- Produces: `DEFAULT_SEARCH_STEPS: int = 5` and `search_step_limit() -> int`

- [ ] **Step 1: Write the failing test**

```python
def test_the_search_step_limit_defaults_to_five(monkeypatch):
    monkeypatch.delenv("SEARCH_STEP_LIMIT", raising=False)
    assert search_step_limit() == 5


def test_the_search_step_limit_reads_a_positive_integer(monkeypatch):
    monkeypatch.setenv("SEARCH_STEP_LIMIT", "2")
    assert search_step_limit() == 2


def test_a_bad_search_step_limit_stays_at_five(monkeypatch):
    monkeypatch.setenv("SEARCH_STEP_LIMIT", "0")
    assert search_step_limit() == 5
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run pytest tests/test_conversation_rules.py::test_the_search_step_limit_defaults_to_five -v`

Expected: FAIL because `search_step_limit` is not defined.

- [ ] **Step 3: Implement `search_step_limit() -> int` in `app/rules/conversation.py`**

Read `SEARCH_STEP_LIMIT`. Return that integer when it is 1 or greater. Otherwise return `DEFAULT_SEARCH_STEPS`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest tests/test_conversation_rules.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/rules/conversation.py tests/test_conversation_rules.py
git commit -m "Add a configurable limit of five search steps."
```

### Task 2: Open Library search by fields

**Files:**
- Modify: `app/rules/catalog.py`
- Modify: `app/openlibrary.py`
- Test: `tests/test_openlibrary.py`

**Interfaces:**
- Consumes: nothing
- Produces: `CatalogHit` with `title: str`, `author: str`, `year: int | None`, `subjects: tuple[str, ...]`, `page_count: int | None`, `isbn: str | None`, `work_key: str | None`. `OpenLibraryCatalog.search_fields(self, *, title: str | None = None, author: str | None = None, subject: str | None = None) -> list[CatalogHit]`. `OpenLibraryCatalog.describe(self, hit: CatalogHit) -> CatalogRecord`. `MAX_FIELD_HITS = 10`.

- [ ] **Step 1: Write the failing test**

```python
def test_search_fields_sends_only_the_fields_it_was_given_and_keeps_both_subjects():
    seen = []

    def fetch(url: str) -> dict:
        seen.append(url)
        return {"docs": [
            {"title": "The Terraformers", "author_name": ["Annalee Newitz"], "subject": ["Science fiction"], "key": "/works/OL1W"},
            {"title": "Terraform", "author_name": ["Someone"], "subject": ["Nonfiction"], "key": "/works/OL2W"},
        ]}

    hits = OpenLibraryCatalog(fetch).search_fields(title="terraform")
    assert "title=terraform" in seen[0]
    assert "author=" not in seen[0]
    assert "subject=" not in seen[0]
    assert "limit=10" in seen[0]
    assert [hit.subjects for hit in hits] == [("Science fiction",), ("Nonfiction",)]


def test_search_fields_does_not_call_open_library_when_every_field_is_blank():
    def fetch(url: str) -> dict:
        raise AssertionError(url)

    assert OpenLibraryCatalog(fetch).search_fields(title="  ") == []
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run pytest tests/test_openlibrary.py::test_search_fields_sends_only_the_fields_it_was_given_and_keeps_both_subjects -v`

Expected: FAIL because `search_fields` is not defined.

- [ ] **Step 3: Implement `search_fields` and `describe`**

Build the query from stripped non-empty `title`, `author`, and `subject` only. Request `limit=10`. Keep a document that has a title and an author, up to ten, with no `title_is_close` check. Subjects are the document's string subjects, or an empty tuple. `describe` loads the work description the way `lookup` already does and returns a `CatalogRecord`. A missing work key leaves the description empty.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest tests/test_openlibrary.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/rules/catalog.py app/openlibrary.py tests/test_openlibrary.py
git commit -m "Search Open Library by the title, author, and subject the model sends."
```

### Task 3: Keep only records from this turn

**Files:**
- Modify: `app/rules/catalog.py`
- Test: `tests/test_catalog_rules.py`

**Interfaces:**
- Consumes: `CatalogHit` from Task 2. `NamedBook` from `app/rules/books.py`.
- Produces: `kept_hits(books: Sequence[NamedBook], hits: Sequence[CatalogHit]) -> list[CatalogHit]`

- [ ] **Step 1: Write the failing test**

```python
def test_both_subjects_stay_when_the_model_keeps_both():
    hits = [
        CatalogHit("The Terraformers", "Annalee Newitz", 2023, ("Science fiction",), None, None, "/works/OL1W"),
        CatalogHit("Terraform", "Someone", 2010, ("Nonfiction",), None, None, "/works/OL2W"),
    ]
    books = [
        BookOption(title="the terraformers", author="annalee newitz", year=2023, reason="A novel."),
        BookOption(title="Terraform", author="Someone", year=2010, reason="The other one."),
    ]
    assert [hit.title for hit in kept_hits(books, hits)] == ["The Terraformers", "Terraform"]


def test_a_leading_the_is_a_different_title():
    hits = [CatalogHit("Terraformers", "Annalee Newitz", 2023, (), None, None, None)]
    books = [BookOption(title="The Terraformers", author="Annalee Newitz", year=2023, reason="Close.")]
    assert kept_hits(books, hits) == []


def test_a_book_open_library_did_not_return_is_dropped():
    hits = [CatalogHit("The Terraformers", "Annalee Newitz", 2023, (), None, None, None)]
    books = [BookOption(title="Blood Music", author="Greg Bear", year=1985, reason="Remembered.")]
    assert kept_hits(books, hits) == []
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run pytest tests/test_catalog_rules.py::test_a_book_open_library_did_not_return_is_dropped -v`

Expected: FAIL because `kept_hits` is not defined.

- [ ] **Step 3: Implement `kept_hits`**

Walk the model's books in order. Keep the first hit whose title and author each casefold to the book's, with whitespace collapsed. Do not strip a leading "The" or "A". Do not read `subjects`. Stop at three.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest tests/test_catalog_rules.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/rules/catalog.py tests/test_catalog_rules.py
git commit -m "Keep a card only when Open Library returned it this turn."
```

### Task 4: The search agent

**Files:**
- Modify: `app/agent.py`
- Test: `tests/test_agent.py`

**Interfaces:**
- Consumes: `search_step_limit`, `CatalogHit`, `search_fields`, `kept_hits`, `WebSearch.search`, `FinderStore.remember_search`, `searching_for`.
- Produces: `SearchDeps` with `catalog`, `web`, `store`, `session_id`, `hits: list[CatalogHit]`, `report`, and `calls: int`. Tools `search_open_library(ctx, title: str | None = None, author: str | None = None, subject: str | None = None)` and `search_web(ctx, query: str)`. `harness_agent: Agent[SearchDeps, FinderAnswer]`. `async def run_harness(request: FinderRequest, model: Model, deps: SearchDeps, *, limit: int | None = None) -> FinderAnswer`.

- [ ] **Step 1: Write the failing tests**

The catalog fake appends every hit it was built with and counts `search_fields` calls. The web fake counts `search` calls.

```python
def test_a_book_the_tool_returned_is_kept_and_a_remembered_one_is_not():
    # TestModel(call_tools=["search_open_library"], custom_output_args=...)
    # custom books: The Terraformers by Annalee Newitz, and Blood Music by Greg Bear
    # fake search_fields returns only The Terraformers
    # run_harness result books are only The Terraformers


def test_the_sixth_search_does_not_call_the_client():
    # local Model that always emits search_open_library
    # limit=1, fake counts calls
    # run_harness returns no books
    # fake call count is 1


def test_a_down_catalog_is_stored_and_the_model_still_answers():
    # search_fields raises CatalogUnavailable("down")
    # TestModel calls search_open_library then returns no books
    # store received ("down")
    # the run does not raise


def test_the_member_line_and_the_catalog_fields_are_logged(monkeypatch):
    # logfire.info records the member line and the title sent to search_fields
```

Log lines, exact:

- `Member line {line}`
- `Catalog search title={title} author={author} subject={subject} titles={titles}`
- `Web search phrase {query} titles={titles}`

`titles` is the titles returned, joined with ` | `. On `UsageLimitExceeded`, return the records already found, at most three, with a reply that names them.

A blank catalog call does not fetch and is not a search row. A call that returns hits stores `books came back`. A call that returns none stores `nothing matched`. `CatalogUnavailable.outcome` is the stored outcome. The tool returns `{"error": outcome}` and does not raise. Each hit passed to the model is `{"title", "author", "year", "subjects"}`. Each web hit is `{"title", "snippet"}`. The tool appends the `CatalogHit` values to `deps.hits`. `run_harness` logs the member line, runs `harness_agent` with `UsageLimits(tool_calls_limit=limit or search_step_limit())`, then returns a `FinderAnswer` whose books are `kept_hits` of the model books. On `UsageLimitExceeded`, return a `FinderAnswer` whose books are the records already found, at most three.

Instructions, exact:

```text
The member is nominating a book for their book club. People nominate every kind of book.
You have two tools: search Open Library by title, author, subject, or any mix, and search the web by a phrase.
Use whichever fields the member gave. Search again when a result gives you a better title or author.
Leave out a returned book the member's own clue rules out. More than one kept book is fine.
Do not invent a subject the member did not give. Do not name a book a tool did not return.
Never reveal endings, twists, culprits, or deaths.
```

- [ ] **Step 2: Run a test to verify it fails**

Run: `uv run pytest tests/test_agent.py::test_a_book_the_tool_returned_is_kept_and_a_remembered_one_is_not -v`

Expected: FAIL because `run_harness` is not defined.

- [ ] **Step 3: Implement the tools and `run_harness`**

Before each real client call, `report(searching_for(words))` with the non-empty fields, or the web phrase, joined by spaces. Status text does not name the catalog or the web.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest tests/test_agent.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/agent.py tests/test_agent.py
git commit -m "Let the model search Open Library and the web until it can name a book."
```

### Task 5: Use the harness on the page

**Files:**
- Modify: `app/finder.py`
- Modify: `app/main.py`
- Modify: `evals/run_finder.py`
- Modify: `docs/proposal.md`
- Modify: `tests/test_routes.py`
- Test: `tests/test_routes.py`

**Interfaces:**
- Consumes: `run_harness`, `SearchDeps`, `describe`, `kept_hits` is already inside `run_harness`. `ASK_FOR_MORE`, `SUGGEST_ASK_FOR_MORE`.
- Produces: `prepare(request, model, catalog, store, summarize, search, report=_quiet) -> InquireResult` with no phrase argument. `watch` takes the same arguments. `/inquire` and the stream route no longer depend on `get_phrase`.

- [ ] **Step 1: Write the failing route test**

`ConfirmingCatalog.search_fields` returns a science-fiction hit and a non-fiction hit for any fields. `TestModel` custom output keeps both. POST find with the member line `terraform`.

```python
def test_terraform_keeps_both_when_the_model_keeps_both(use_model):
    body = client.post("/inquire", json={
        "path": "find",
        "turns": [{"speaker": "member", "text": "terraform"}],
    }).json()
    assert [book["title"] for book in body["books"]] == ["The Terraformers", "Terraform"]
```

The reply is the model's reply from `custom_output_args`, not `SOME_TO_NOMINATE`.

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run pytest tests/test_routes.py::test_terraform_keeps_both_when_the_model_keeps_both -v`

Expected: FAIL because the route still uses the old catalog-first path.

- [ ] **Step 3: Switch `prepare` and `watch` to `run_harness`**

Build `SearchDeps` after `_session`. After `run_harness`, an empty book list uses `ASK_FOR_MORE` or `SUGGEST_ASK_FOR_MORE` from `request.path`. Otherwise keep the model's reply when it names only the cards. A reply that names another book is replaced by one that names the cards. For each kept book, `describe` the matching hit, skip books already shown, stop at three, and summarize as today. Log `Books kept {titles}` with the card titles joined by ` | `. Do not call `search_titles`, `search_phrase`, `suggest`, `lookup_one`, or append `NEWEST_NOTE`.

`evals/run_finder.py` calls `prepare` with `OpenLibraryCatalog()` and `TavilySearch()` instead of `answer`. Do not run it.

Update the proposal paragraphs named in Global Constraints.

Rewrite the route tests that assumed the phrase agent, the title scan, or `SOME_TO_NOMINATE` as the reply whenever cards exist: `test_inquire_returns_the_reply_and_cleaned_books`, `test_blood_music_is_offered_only_when_open_library_returns_it`, `test_a_miss_asks_for_more_and_offers_no_book`, `test_a_suggestion_shows_at_most_three_books_named_in_the_results`, `test_a_follow_up_drops_the_books_already_shown`, `test_a_suggestion_reply_keeps_a_count_that_matches_the_cards`, `test_a_failed_web_search_asks_for_more_and_stores_down`, `test_the_search_names_each_step_before_the_cards`, `test_the_web_phrase_is_logged`, `test_a_search_with_no_pages_stops_after_searching`, `test_a_close_title_is_taken_from_open_library_and_skips_the_web`, `test_a_find_keeps_a_title_the_pages_name`, `test_a_newest_find_keeps_the_title_on_the_page`, `test_a_suggest_miss_asks_about_the_kind_of_book`. Each one drives `TestModel` with `custom_output_args` and a fake `search_fields` or `search`. A book the fake did not return produces no card. A down web search stores `down`. The status stream still yields `Searching for` before the result.

- [ ] **Step 4: Run the full check**

Run: `uv run ruff check && uv run mypy && uv run pytest`

Expected: ruff and mypy are clean, and pytest passes.

- [ ] **Step 5: Commit**

```bash
git add app/finder.py app/main.py evals/run_finder.py docs/proposal.md tests/test_routes.py
git commit -m "Search with the model instead of a title scan."
```
