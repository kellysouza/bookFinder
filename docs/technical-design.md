# Book finder: technical design and project plan

This is the design of the app as it works now, what is finished, and the work still left for the Module 12 final. `docs/proposal.md` is the product spec. This file records the design and the remaining plan. If the two disagree, the proposal wins until that section is changed.

The last commit on `final-project-requirements` is `07d5288`. The nominations screen, the search box on that screen, the source labels, the spinners, and the form leaving the chat after save are local changes and are not in that commit.

## What the member does

A book club member nominates a book they half remember, or a kind of book they want. The club's Add a Book form needs a title or author that is already close. This finder starts from a scrap or a description and ends with one Open Library book and a summary.

Two screens:

- `/` is the chat. The member chooses **I have one in mind** or **I need help coming up with one**, then sends clues. Up to three cards stay above the box. A named kind of book has to be what the book is: a space romance is a romance set in space, and science fiction that only mentions a relationship is left out. **Use this book** opens a form with title, author, and an editable summary. **Save** writes the nomination. While that request runs, the button says **Saving** and a second click does nothing. After a successful save, the form leaves the chat. A line points to the nominations list.
- `/saved` is the nominations list, linked as **Nominations**. It is not on the chat screen. **Search nominations** compares the query with saved summaries by meaning. While that search runs, the button says **Searching**. The list stays until the matches replace it. While the list itself is loading, the page says **Loading nominations**.

Page count is stored when Open Library has one. The form does not ask for it.

## Design

```mermaid
flowchart LR
  browser[Browser]
  routes[FastAPI routes]
  finder[Finder]
  agent[Finder agent]
  summary[Summary call]
  catalog[Open Library]
  store[Postgres library]
  embed[Embeddings]
  browser --> routes
  routes --> finder
  finder --> agent
  finder --> catalog
  finder --> summary
  finder --> store
  store --> embed
  routes --> store
```

`app/main.py` is routes and pages only. It does not decide whether a save is allowed or which book may be shown.

| Piece | Module | Job |
| --- | --- | --- |
| Chat agent | `app/agent.py` | One reply and up to three likely books. Model `claude-haiku-5.5` through `LLM_API_GATEWAY`. No temperature is sent. That model accepts only temperature 1. |
| Catalog check | `app/finder.py`, `app/openlibrary.py`, `app/rules/catalog.py` | Each named book is kept only when Open Library returns the same book. A miss asks for more and shows no card. |
| Summary | `app/summary.py` | One call per kept book. A usable Open Library description is rewritten. Otherwise the model may use what it already knows. The card shows that one summary and does not name Open Library. An empty summary stays empty. A death that is the premise may stay. A summary that gives away the ending is left empty, and that does not fail the request. |
| Save rules | `app/rules/nomination.py` | Reject a blank title or author, a closed meeting, or a second nomination in the same session. A rejection writes nothing. |
| Store | `app/library.py`, `db/queries.py` | Sessions, searches, works, authors, offerings, nominations, and passages. Postgres is the production store. Tests use a memory store. |
| Meaning search | `app/embeddings.py`, `app/rules/search.py` | `text-embedding-3-small`, 1536 dimensions. A passage is stored once, when the member saves. The hash covers the model, the text, and where it came from. Cosine similarity below 0.35 is not shown. |
| Pages | `app/page.html`, `app/saved.html` | The chat and the nominations screen. |

A book the model names is not stored until Open Library confirms it and the member sees it. Save is the only way a nomination is created. The nominations screen is the list the member reopens. The club's voting app is not in this repository. `post_succeeded` is true when the local save succeeds.

### Records

- **Session:** one conversation.
- **Search:** one Open Library lookup and how it ended: books came back, nothing matched, rate-limiting, or down.
- **Work:** one confirmed book. Title, page count when present, ISBN, and the Open Library description.
- **Author** and **authorship:** one spelling of a person, and which books are theirs.
- **Offering:** this session showed this book.
- **Nomination:** the description the member saved. One nomination per session. Deleting the session leaves the nomination and clears the session link.
- **Meeting:** one row, id 1. Saves are refused when `accepting_nominations` is false.
- **Passage:** a stored description and a `vector(1536)` embedding. Source is `open_library`, `member_saved`, or `member_typed`. **Search nominations** shows `member_saved` hits only: the title and the saved description.

### Summary source

A usable Open Library description has at least 40 characters, and at least four in five of its letters are basic Latin letters. The member sees one summary. The page does not say whether it was rewritten from the catalog or from what the model already knew. The catalog description is still kept on the work.

## Done

These match the Module 12 app requirements that can be checked in the repository and in the local app.

- Browser workflow for the proposal's task: find or suggest, Open Library check, visible source, editable summary, save, and reopen.
- An LLM returns structured books. Open Library is the lookup. Postgres stores linked records that survive a restart.
- A feature the member can try uses embeddings in pgvector: **Search nominations**.
- Pydantic Evals set `finder-v1`, 15 cases, a code check, and a judge (`gpt-4.1-nano`). Baseline `claude-haiku-5.5` and a second run that changes the model to `gemini-3.5-flash`. Both scored 15 of 15 on the code check and the judge. Results are in `evals/results/` and `docs/EVALUATIONS.md`, with `docs/evaluations-chart.svg`.
- The proposal's three acceptance criteria name their tests, including the closed-meeting failure.
- Ruff, mypy, and pytest run in GitHub Actions. Tests use `TestModel` and do not call a real model.
- Dockerfile, `uv.lock`, a Cloud Run workflow on push to `main` (`bookfinder`, `us-east1`, `--max-instances=2`), and a README diagram of the browser, Cloud Run, the agent, Open Library, Neon, and the gateway.
- `db/app_role.sql` is the restricted login. It has not been applied.
- Logfire is configured in `app/telemetry.py`. It traces each HTTP request, each agent run, HTTP calls, and database queries. `LOGFIRE_TOKEN` is set, and a test span was accepted by the `book-finder` project.

## Not done

- The screen changes listed at the top are uncommitted.
- No public Cloud Run URL. The README still has placeholders for the URL and the three-minute demo. The app has not been checked from another machine.
- GitHub secrets `GCP_WORKLOAD_IDENTITY_PROVIDER` and `GCP_SERVICE_ACCOUNT` are not set, so the deploy workflow cannot succeed. Secret Manager is not holding `DATABASE_URL`, `LLM_API_TOKEN`, and `LLM_API_GATEWAY` for that service.
- The database role in `db/app_role.sql` has not been created, and Cloud Run is not connecting as that role.
- No spending limit on the model key. The instance cap is in the workflow only.
- The Logfire write token is in `.env`. The dev server has to be started after that save, or it keeps the empty token it loaded at startup.
- The person reading in `docs/EVALUATIONS.md` is a coding agent, not the student. The judge passed two replies that state a death.
- The latest required green Actions run is on `main`. This work is on `final-project-requirements`.
- `docs/reflection.pdf` and `docs/presentation.pdf` are drafts. The reflection is not the student's own account. The slides are an outline.
- No presentation slot, no URL on the sign-up sheet, and no three-minute recording.

Dates from Module 12: the public URL goes on the sign-up sheet by December 14 for a December 15 talk, or by December 16 for a December 17 talk. The recording is made before the talk. All files are due Friday, December 18, 2026, at 11:59 p.m. HST.

## Project plan

The order below is the remaining work. Steps 1 and 2 are code and repository. Steps 3 through 6 need the student's accounts and the student's own writing. Do not invent the reflection.

1. Commit the local screen changes on `final-project-requirements` and update the pull request. Leave `main` for the person who reviews it.
2. Read the saved replies in `evals/results/` against the rubric in `docs/EVALUATIONS.md`. Replace the coding-agent column with that reading, and say where it disagrees with the judge.
3. Create the `bookfinder_app` role from `db/app_role.sql`. Put its connection string, `LLM_API_TOKEN`, and `LLM_API_GATEWAY` in Secret Manager. Set a spending limit on the model key. Add `LOGFIRE_TOKEN` if traces should be uploaded.
4. Set the two Google Cloud GitHub secrets, push to `main` only after review, and confirm the Cloud Run deploy. Open the public URL from another machine and finish one nomination.
5. Put that URL in the README. Record the three-minute demo of the same workflow and link the video. Add the URL to the sign-up sheet before the date for that presentation day.
6. Replace `docs/reflection.pdf` with about one page in the student's own words. The moment they chose: suggestions named books from the model's memory and the results were poor, so the order was changed. The model now writes one search phrase from every member line in the session, Tavily returns the pages, and Open Library is the source of the book details before at most three cards are shown. The model is the brain that uses those two tools. It is not the source of the book on a suggestion. The page should say what was tried, what happened, and what to do differently next time. Revise `docs/presentation.pdf` to the 8-minute talk: the member and the task, the README diagram, one live run, one eval result, and one next improvement. One live-run point to keep: on suggest, the search phrase is built from every member line in the session, the current message and the earlier ones. A follow-up is folded into that phrase. The member does not see it. The Logfire phrase span for "space romance" plus "lighter, more YA" is the example.

Left out of this plan unless the proposal changes: a keyword search beside the meaning search, and returning 201 from `POST /nominations`. The lectures mention both. Module 12 does not require them. The voting app and accounts stay outside this version. Suggest searches the web with Tavily, then confirms names in Open Library. Find does not.
