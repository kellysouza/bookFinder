# Instructions for coding agents

A book finder that helps a book club member find and nominate a book they have in mind, or find a book of a type they like.  
The full proposal is in docs/proposal.md.

## Spec

- `docs/proposal.md` is the spec. When a decision is made in a conversation (a feature added or left out, a limit or value chosen, an open question answered), edit the section the decision belongs to so that it states the decision, in the same change, and name that section in the pull request Summary. Change only what the decision affects. Do not add a dated log, approval history, or status notes; git and `docs/superpowers/` keep the history.
- A design under `docs/superpowers/specs/` covers one change; `docs/proposal.md` covers the whole project. If the two disagree, ask before building.

## Layout

- `app/main.py`: FastAPI routes and the page. No business rules here.
- `app/db.py`: the Postgres connection.
- `db/migrations/`: schema changes run with dbmate.
- `db/seed.py`: sample rows for an empty database.
- `db/queries.py`: SQL for questions the finder asks its data.
- `app/agent.py`: the Pydantic AI agent and its output model.
- `app/rules/`: business rules in plain Python. No FastAPI, no LLM client.
  - `app/rules/nomination.py`: whether a save is accepted.
  - `app/rules/books.py`: cleaning the model's book list.
  - `app/rules/conversation.py`: the limits on a conversation.
  - `app/rules/catalog.py`: which Open Library record may be shown, its link, and where a summary comes from.
  - `app/rules/search.py`: the similarity threshold for search by meaning.
  - `app/rules/web.py`: one page a web search returned.
 - `app/rules/progress.py`: the status lines shown while a search runs.
  - `app/rules/series.py`: when the finder may say where a book falls in a series.
  - `app/rules/voice.py`: how much of a reply is read aloud.
  - `app/rules/readback.py`: how the guide's read-back phrase may look.
  - `app/rules/spoilers.py`: which member lines get the spoiler check, and the guide's no-spoilers line.
- `app/openlibrary.py`: the Open Library HTTP client.
- `app/websearch.py`: the Tavily search client. Tests pass in a fake post.
- `app/voice.py`: the ElevenLabs voice that reads the guide's reply aloud. Tests pass in a fake post.
- `app/summary.py`: the summary call.
- `app/readback.py`: the read-back call that says the guide's first search in friendly words. Page only; the search is unchanged.
- `app/spoilers.py`: the spoiler check, a small call that reads a follow-up before the finder does. Tests pass in a fake check.
- `app/finder.py`: confirm the model's books, then store the search.
- `app/embeddings.py`: the gateway embedder and the fake embedder.
- `app/telemetry.py`: Logfire tracing for the app and the evaluations.
- `app/library.py`: the store. Postgres is the production store.
- `scripts/evaluate_finder.py`: a hand-run check of the finder against the real model, with its cases in `scripts/finder_cases.json`. Not run by pytest.
- `scripts/embed_shelf.py`: a hand-run backfill that embeds the descriptions of shelf books with none stored, such as seed rows.
- `evals/`: the Pydantic Evals set. Not run by pytest.
- This is the starting layout. When a module takes on a second responsibility, split it by responsibility (for example, `app/rules.py` into `app/rules/quota.py` and `app/rules/scope.py`) and update this section in the same change.

## Commands

```bash
uv run fastapi dev app/main.py   # run the app
uv run ruff check                # lint, including the complexity limit
uv run mypy                      # check types
uv run pytest                    # run the tests
```

## Deployment

- A merge to `main` deploys. A Google Cloud Build trigger in `us-central1` builds the `Dockerfile` and deploys it to the `bookfinder` Cloud Run service at https://bookfinder-69962332758.us-central1.run.app/. GitHub Actions (`.github/workflows/tests.yml`) only runs the checks. Do not add a deploy workflow.
- The service reads `DATABASE_URL`, `LLM_API_TOKEN`, `LLM_API_GATEWAY`, `TAVILY_API_KEY`, and the optional `ELEVENLABS_API_KEY` from Secret Manager. They are set on the service, so each new revision keeps them. A new setting has to be added on the service by the person; say so in the pull request.
- The database is Neon Postgres with pgvector. The app connects as the `bookfinder_app` role from `db/app_role.sql`, not as the owner. A change that needs a new grant, or a migration, has to be run in Neon as the owner by the person; put the SQL in the pull request.
- The service has a maximum of 2 instances. The image sets `OPENAPI_URL` empty, so `/docs` is hidden in production.
- A commit message with `[ci skip]` or `[skip ci]` skips both the checks and the deploy.

## Rules

- Tests never call a real model. Use `TestModel` with
`override_allow_model_requests(False)`.
- Read `LLM_API_TOKEN`, `LLM_API_GATEWAY`, and `DATABASE_URL` from the environment. Never
write a key into a file other than `.env`.
- Run `uv run ruff check`, `uv run mypy`, and `uv run pytest` after every
change, and include their output in your report. Do not report a change as
done while any of them fails.
- Never weaken a check to make it pass: do not raise `max-complexity`, add a
`# noqa` or `# type: ignore` comment, or skip a test.

## Changes

- Never commit to `main`. Make each change on its own branch and open a pull
  request with `gh pr create`. The description has a `## Summary` section
  (what changed and why, citing docs/proposal.md) and a `## Test plan`
  checklist (checked items were run; unchecked items are left for the reviewer).
- Every pull request description includes a Mermaid diagram of the change.
- After pushing, run `gh pr checks --watch` and report the result.
- Never merge a pull request. The person merges after reviewing it.
