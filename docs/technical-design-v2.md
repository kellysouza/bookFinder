# Book finder: technical design (v2)

This is the design of the app as it runs now. `docs/proposal.md` is the spec and wins when the two disagree. `AGENTS.md` has the module layout, commands, and deployment rules. The first version, from November 28, is `docs/technical-design-v1.md`.

## What the member does

A book club member finds a book they half remember, or gets ideas for a kind of book, and adds one to the club's shelf. The live app is https://bookfinder-69962332758.us-central1.run.app/.

- **`/`, the guide.** The front screen is a path that forks to the Magic Bookshop (the wizard) or the Library (the librarian). The member chooses find (one book in mind) or suggest (ideas), then sends clues one line at a time. Status lines in the guide's voice show while a search runs. Up to three cards show above the box. Each card has title, author, a summary, a source line, and a "Found via" link when a web page led to it. Choosing a card opens the Add to shelf form, with the description prefilled from the summary and a regenerate icon when Open Library has a usable description.
- **`/saved`, the shelf.** One shared list for every visitor, since there are no logins. It is a sideways-scrolling bookcase with gem sort buttons, Search the shelf, Clear and see all, and Delete with a confirm step.

The look is a pixel game, dark by default, with a light theme switch. The guide changes only the wording of fixed lines and the reply's voice, never the books, facts, or limits.

## Design

```mermaid
flowchart LR
  browser[Browser] --> routes[FastAPI routes]
  routes --> finder[Finder]
  finder --> agent[Pydantic AI agent]
  agent --> web[Tavily web search]
  agent --> ol[Open Library]
  finder --> summary[Summary call]
  finder --> store[Postgres store]
  routes --> store
  store --> embed[Embeddings]
  routes -. traces .-> logfire[Logfire]
```

| Piece | Module | Job |
| --- | --- | --- |
| Routes and pages | `app/main.py`, `app/page.html`, `app/saved.html` | Pages and JSON routes only. No business rules. |
| Agent | `app/agent.py` | One agent for find and suggest, with two tools: search Open Library and search the web. Default model `claude-haiku-5.5` through the course gateway, with prompt caching on the Claude route. At most 5 tool calls a turn (`SEARCH_STEP_LIMIT`). Each turn's prompt (after the cached instructions) names today's date, so "recent" and "newer than 2020" are judged against now, not the model's training cutoff. |
| Finder | `app/finder.py` | Runs the agent, keeps only Open Library records from this turn that the model kept (at most three), writes summaries, stores the search, and streams status lines. The finder is not told about the shelf: its instructions and prompt never mention it, because the model called books it had just found "already on the shelf" even when the shelf list it was given was empty. Search the shelf is only on the shelf screen. |
| Rules | `app/rules/` | Plain Python: save rules, cleaning the model's books, conversation limits, which record may be a card and its link, shelf search cutoffs, web pages, status lines, and series order. |
| Summary | `app/summary.py` | One call per card. A usable Open Library description (at least 40 characters, mostly basic Latin letters) is rewritten in the model's words; otherwise the model may use what it knows. No endings, twists, or culprits. A failure leaves the summary empty and keeps the card. |
| Store | `app/library.py`, `db/queries.py` | Postgres in production, an in-memory store in tests. |
| Embeddings | `app/embeddings.py` | `text-embedding-3-small`, 1536 dimensions, stored in pgvector. |
| Clients | `app/openlibrary.py`, `app/websearch.py` | Open Library (no key) and Tavily basic search (`TAVILY_API_KEY`). |
| Voice | `app/voice.py`, `app/rules/voice.py` | ElevenLabs text to speech for the guide's reply (`ELEVENLABS_API_KEY`), at most 400 characters. |
| Tracing | `app/telemetry.py` | Logfire span per member line, with each tool call, its reason, what came back, and each dropped book. |

### Routes

- `POST /inquire` returns a reply and up to three cards. `POST /inquire/progress` does the same and streams status lines as NDJSON first.
- `POST /summary/new` writes a new summary from the Open Library description only, with no web search. It returns 422 without a usable description.
- `GET`, `POST /nominations`, `DELETE /nominations/{id}`, and `POST /nominations/search` list, add, delete, and search the shelf. The UI says "shelf"; the database and API keep "nominations" for the later tie-in to the club's voting app.

### Cards and the source line

A card is an Open Library record returned this turn that the model kept. Each card ends with "Title and author from the Open Library record", linked to the work page when there is a work key, then where the summary came from: "Summary rewritten from the Open Library description." or "Summary written by AI, with no source to check it against." A "Found via" link names a web page from this turn that names the book.

### Shelf search

A search of three or more letters first matches part of a title or author name. Then it adds books close in meaning, up to five in all. The best meaning match needs a cosine similarity of 0.34. Any other book needs 0.38, or must be within 0.04 of the best match, and is not shown when more than 0.25 below it. A title or author match does not set the best score.

### Guide asides

While a reply is on its way, the guide says short fixed lines in its own voice, shown in the chat and spoken when voice chat is on: one acknowledgement (on the first message of a search it comes right after the member sends and fits the path; on a later message it is a general "let me look that up" line and waits until the finder starts working, so a thank-you or a plea for a spoiler gets none), and, on the first message of a search only, one that reads back what the finder is looking for. The read-back takes the first search query from the progress stream and asks `POST /readback`, a small separate model call (`app/readback.py`), to say it in friendly words ("a book where the main character says amaze amaze amaze"); the query and the search are unchanged, and the call is not part of the finder agent, so the evaluations are unaffected. A failed or slow call (over 5 seconds), or an answer that arrives first, means no read-back. A follow-up gets only the one quick line. The wizard talks of the cauldron and the archives (and calls it by name, "Cauldron, show me...", when he speaks to it directly), the librarian of the card catalog, the shelves and the stacks. A line is never the same twice in a row. When voice chat is on, every line the guide puts in the chat is read aloud: the greeting (when the member starts a search with a click), the acknowledgement, the read-back, any question asking for more, and the answer. The musings in the scene's speech bubble are not read. The asides are not sent to the finder, so the agent prompt and the evaluations are unchanged.

While the finder works, a Stop button takes Send's place. Stop ends the search: the page stops listening, and the server cancels the agent run, so it makes no more model or search calls (calls already made are still paid for). The member's message and the guide's lines for that turn leave the chat, the message goes back in the box to reword, and the guide says one fixed line ("Oh! Of course, dear. Tell me again!"). The finder never sees the stopped message. The agent prompt is unchanged.

### Spoiler questions

Before the finder sees a follow-up (never the first message of a search), a small separate model call (`app/spoilers.py`) reads it with the conversation and the cards shown, and judges whether it asks how anything in the story turns out: who dies or survives (a named character or anyone at all), who wins a battle or war, whether a quest succeeds, how the book ends, who did it, or the twist. Questions about length, reviews, reading level, the opening setup, or whether a book suits a reader are not spoilers. If it does, the guide answers with a fixed line in its own voice (the librarian: "Oh, I can't tell you that, dear! You'll have to read it and find out."), with no finder run and no search, so no status line is sent and the guide says no look-it-up line first. A request for a book ("a whodunit", "To Kill a Mockingbird") is not a spoiler question. A failed or slow check (over 3 seconds) lets the finder answer as before. This was added because the prompt's "never reveal deaths" let answers like "Rocky survives" through. It is a judgment of meaning, not a word list. The agent prompt is unchanged, and the evaluation cases are all first messages, so the evaluations are unaffected.

### Voice chat

Off unless the page is opened with `?voice=on`, which the browser then remembers; `?voice=off` turns it off. `?voice=test` is on too, but for practice runs: the page asks `/speak` for the cheaper fast model (Flash v2.5, no cues) for both guides, so rehearsals cost half; `?voice=on` gives the full voices for the demo. Fixed lines repeat, so they are cached twice: the server process keeps the last 200 spoken lines (a repeat returns at once and costs no credits), and the page keeps each clip it fetched. The page fetches both guides' greetings when it loads, the guide's two follow-up lines whenever a search starts, and the acknowledgements for the chosen path (find or suggest) when the member picks it, so those play without a pause. When on, a microphone button beside Send fills the message box from speech (the browser's speech recognition; the member still presses Send, and Chrome sends the audio to Google to transcribe). The guide reads its reply aloud through `POST /speak`, which calls ElevenLabs with the library voice "Old Wizard" for the wizard (Flash v2.5 model, speed 1.1) and "BookFinder Librarian 2", a voice designed in the ElevenLabs account, for the librarian (v3 model, normal speed). On Flash every librarian voice sounded flat, so she uses v3, which costs twice the credits per character and starts a little later, and each of her lines gets one acting cue in front: "[excited]" for a line that ends with "!" and "[cheerfully]" otherwise. She is meant to sound thrilled that the member loves books, never bothered: her fixed lines are eager, and her voice line in the turn prompt says she is thrilled to meet a reader. The wizard gets no cue, since Flash would read it aloud. While a bubble is being read aloud it shows a small skip button that skips the rest of that bubble (the next queued line then plays); Esc skips the line and anything queued after it. A card being read shows the same button, which stops the rest of the card. Each book card has a read-aloud button (top right) that reads the title, author, year, why it fits and the summary, even when the guide is muted. The title line is its own short clip, fetched as soon as the card appears (when voice is on and not muted), so reading starts at once, and the rest follows in pieces of up to 200 characters, all fetched at once so each is ready when the one before it ends. The source line is not read. In the reply as read aloud (not as shown), each book title from the cards gets a short pause before it and quotes around it, so two books do not run together. Only the reply is read, never the cards, once per reply, and at most 400 characters, ending at a full sentence. The page reads the reply a sentence at a time (a very short sentence goes with the next, up to 80 characters): every sentence is fetched at once, and the first, being short, comes back soonest, so the guide starts speaking while the rest load. The page keeps to the same 400 characters in all. Skip on a reply skips the rest of that reply. Without `ELEVENLABS_API_KEY`, or on any ElevenLabs error, `/speak` returns 503 and the page stays silent. A speaker button in the header mutes it, and "Guide voices by elevenlabs.io" shows under the message box, as the free plan requires. Browsers without speech recognition, such as Firefox, get no microphone. The agent prompt and evaluations are unchanged.

### Records

Session, search (one tool call and how it ended), work, author, authorship, offering (this session showed this book), nomination (created only on save; one per session), meeting, and passage (a stored description and its embedding: `open_library`, `member_saved`, or `member_typed`). A save is rejected, with nothing written, for a blank description, a missing title or author, a closed meeting, or a second nomination in the session.

## Deployment

A merge to `main` triggers a Cloud Build that deploys the `bookfinder` Cloud Run service in `us-central1`. GitHub Actions only runs ruff, mypy, and pytest. Secrets (`DATABASE_URL`, `LLM_API_TOKEN`, `LLM_API_GATEWAY`, `TAVILY_API_KEY`, and the optional `ELEVENLABS_API_KEY`) come from Secret Manager. The database is Neon Postgres with pgvector, and the app connects as the restricted `bookfinder_app` role from `db/app_role.sql`. That role can read and insert, update a session, and delete a nomination and its saved description. Its delete on `passages` is narrowed by a row-level policy: it can delete only a `member_saved` passage, never an Open Library description or a line the member typed. The delete statement picks the one saved description that belongs to the nomination. `[skip ci]` in a commit message skips both the checks and the deploy.

## Evaluations and known gaps

The Pydantic Evals set, its results on Haiku and Gemini, and the known gaps from the December 12 code review are in `docs/EVALUATIONS.md` under "Limitations and future work".
