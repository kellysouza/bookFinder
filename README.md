# Book finder

A book club member describes a book they have in mind, or a kind of book they want, and the finder names up to three books that Open Library confirms. They edit the summary and add the book to the shelf, a list of books members want, which they can reopen later. On the shelf screen, Search the shelf finds a saved book from a description of it.

The public app is https://bookfinder-69962332758.us-central1.run.app/. The three-minute demo goes here after it is recorded.

## How a save moves

```mermaid
flowchart LR
  browser[Browser] <--> api["FastAPI on Cloud Run<br/>keys in Secret Manager"]
  api -- "Add to shelf" --> neon[("Neon Postgres<br/>shelf database, pgvector")]
  neon -- "check shelf first" --> instructions
  api --> agent
  subgraph agent["Agent = loop(model + harness)"]
    direction TB
    model(["Model: Claude Haiku via the course gateway<br/>writes the search words, picks the tools"])
    subgraph harness["Harness (app code)"]
      direction TB
      instructions["Instructions<br/>how to find a book, matching shelf books, guide's voice"]
      searchWeb["Tool: search_web"]
      searchOL["Tool: search_open_library"]
      checks["Checks and limits<br/>at most 5 searches a turn; a reply naming an unconfirmed book goes back to be rewritten"]
    end
    model -- "asks for a tool" --> harness
    harness -- "results" --> model
  end
  searchWeb --> tavily["Tavily web search<br/>plot to title, author"]
  searchOL --> openLibrary["Open Library<br/>confirms the book"]
  agent -. "traces every step" .-> logfire[Logfire]
  api -. "reads the reply aloud (optional, ?voice=on)" .-> elevenlabs["ElevenLabs<br/>wizard and librarian voices"]
```

The browser posts the conversation to FastAPI. The agent searches the web when the member gives only a thin clue, such as a word from the title or a plot memory, and uses the pages to learn the real title and author. It names likely books. Open Library has to return the same book before a card is shown, and the card shows that record. A summary is drafted from the Open Library description when that description is usable. Save writes the session, the book, and the nomination in Postgres. Search the shelf embeds the stored descriptions and orders them with pgvector. Each member line, with every search, its reason, and what came back, is traced to Logfire when `LOGFIRE_TOKEN` is set.

## Run it locally

Copy `.env.example` to `.env` and fill in `LLM_API_GATEWAY`, `LLM_API_TOKEN`, and `DATABASE_URL`. Then:

```bash
uv run fastapi dev app/main.py
```

## Checks

```bash
uv run ruff check
uv run mypy
uv run pytest
```

The model-quality run is separate from pytest:

```bash
uv run python -m evals.run_finder --repeat 3
uv run python -m evals.run_finder --model gemini-3.5-flash --repeat 3
```

`--repeat 3` runs each case three times, as the saved results were made.

The write-up is `docs/EVALUATIONS.md`.

## Deploy

A push to `main` runs a Cloud Build trigger in `us-central1`, which builds this `Dockerfile` and deploys it to the `bookfinder` Cloud Run service. The service has a maximum of 2 instances and reads `DATABASE_URL`, `LLM_API_TOKEN`, `LLM_API_GATEWAY`, and `TAVILY_API_KEY` from Secret Manager. Those settings live on the service, so each new revision keeps them. GitHub Actions runs the checks only.

A commit message that contains `[ci skip]` or `[skip ci]` skips the GitHub Actions checks and the Cloud Build trigger. The app routes still deploy when the message does not contain either phrase.

The image sets `OPENAPI_URL` empty, so the deployed app does not serve `/docs`, `/redoc`, or `/openapi.json`. Leave `OPENAPI_URL` unset in `.env` to keep `/docs` on your machine.

Create the app login in `db/app_role.sql` as the database owner, put that role's connection string in the `DATABASE_URL` secret, and set a spending limit on the model key before sharing the public URL. Cloud Run's instance cap is the other limit.

`LOGFIRE_TOKEN` is optional. When it is set, agent calls are sent to Logfire.
