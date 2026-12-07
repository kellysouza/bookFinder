# Search harness

## Intent

This is a book finder for any book a member might nominate. Nothing in the search requires a genre. The member gives whatever they remember: a title, an author, a subject, or a mix. The model decides how to search Open Library and the web, in any order, more than once if it needs to. It reads what came back and keeps the books that fit the clue the member actually gave. It leaves out a book that clue rules out. A member who says "scifi terraform" has given a subject. Open Library may return a non-fiction book about terraform and a science-fiction novel. The model keeps the novel, and it may keep more than one. It leaves out the non-fiction book because this member ruled it out, not because the finder only looks for science fiction. A member who says "terraform" and nothing else has not ruled the non-fiction book out. The code does not decide which words to search, and it does not decide which returned book fits.

## Goals

- One agent, used for find and suggest, with two tools: search Open Library, and search the web.
- The Open Library tool takes a title, an author, a subject, or any mix. Empty fields are left out of the request.
- The web tool takes one phrase the model writes.
- The model may call the tools in any order, and may call them again with what an earlier call revealed.
- A run stops after 5 tool calls. That limit is configurable and starts at 5. Shorter is better. Raising it is a setting change.
- The trace records the member's line, each tool call and the words sent, what came back, and the books the model kept.
- A card is a record Open Library returned during this turn that the model kept. The page shows at most three.
- The jacket summary, the nomination save, and the plain status lines stay as they are.

## Non-goals

- No new rule that classifies genre, subject, or title shape in code.
- No standing requirement that a result be science fiction, or any other genre. A subject counts only when the member gave it.
- The summary call does not search.
- The saved evaluations are not rerun.
- The member-facing page does not gain a log of tool names. The trace is where the steps are read.
- Pull request 9's catalog-query log is replaced by this trace. It is not kept beside it.

## Anti-goals

- The code pulls title-like words out of the member's line and searches those before the model runs.
- The code keeps or drops a hit because the title is close to the query, one letter off, or a longer subtitle.
- The code keeps a web title only when that title appears inside a page.
- A card is a book the model remembers and Open Library did not return on this turn.
- One message runs past the tool-call limit.

## Constraints

- Tests use `TestModel` and fakes. They do not call a live model, Tavily, or Open Library.
- `docs/proposal.md` is updated in the same change, in the sections that describe the find path, the suggest path, the three model calls, and the stored search. Those sections say the model searches with the tools, judges the hits, and a card is an Open Library record from this turn that the model kept.
- Each tool call stores a search row: the words sent, and whether books or pages came back, nothing matched, or the call was down.
- Open Library and Tavily stay the clients. The tool is a new way to call them.

## Approaches

1. **The model calls the searches.** One Pydantic AI agent has the two tools and returns the reply and the books. The loop is the agent's own tool loop, capped with `UsageLimits.tool_calls_limit`. Chosen. The model can go from a partial title to the web and back to Open Library, and it can see a mixed catalog result and keep only what fits.
2. **The model names one step, and the code runs it.** Each pass returns "search Open Library", "search the web", or "stop". Set aside. The decision is easier to log as data, and the model cannot make two searches in one step. The tool loop already logs each call.

A third idea, one plan up front and a fixed sequence of searches, cannot go back and forth. It was dropped.

## The flow

```mermaid
flowchart TD
  line[Member line] --> agent[Agent reads the conversation]
  agent --> choice{Next step}
  choice -->|Open Library fields| library[Open Library returns records]
  choice -->|Web phrase| web[Web search returns pages]
  library --> judge[Model keeps books that fit and drops books the clue rules out]
  web --> judge
  judge --> choice
  judge -->|Done, or five tool calls| cards[Cards are kept records from this turn, at most three]
  cards --> summary[Summary call for each card]
```

1. Log the member's latest line.
2. The agent sees the path, the books already on the page, and the conversation. Instructions tell it what each tool is for, and the model chooses which to call. The web search is for a thin clue: a word from the title, a subject, or a description, and not yet a full title and author. Open Library is the lookup once a title, an author, or both are known, and a subject is sent only with one of those. The model may search again. It must leave out a returned book the member's own clue rules out, including a book whose title lacks a word the member said is in the name. More than one kept book is fine. People nominate every kind of book. The instructions do not tell it which words are titles, and they do not name a genre the results must match.
3. Open Library tool. Build the search from the fields the model sent. Ask for up to 10 documents. Give the model each record's title, author, year, and subjects. Do not fetch a work description here. Do not filter the documents by title closeness. Log the fields and the titles returned.
4. Web tool. One Tavily search, the existing hit cap. Give the model each hit's title and snippet. Log the phrase and the hit titles. The model uses those pages to learn a title or an author, then searches Open Library. A page does not become a card by itself.
5. The agent returns a reply and the books it kept. A returned book whose title and author are not one of this turn's Open Library records is dropped. Case does not matter. This check only asks whether Open Library returned that record. It does not ask whether the record fits the clue. Fitting is the model's decision. When the member said "scifi terraform", the non-fiction book was returned and the model leaves it out. When the member did not give a subject, the model does not invent one.
6. At most three kept records are shown. Each gets the summary call it gets today. Books already on the page stay off the new list.
7. When the tool-call limit is reached, the agent answers from the records already returned. A record found on an earlier search is still a card. If the run stops before that answer, those records are shown, at most three. No cards means the reply asks for another clue. A down catalog or web search is logged and returned to the model as a failed call, so it can try the other tool if a call remains.
8. The status line can say "Searching for" plus the words sent. It still does not name Open Library, Tavily, or the model.

## What leaves the page path

The page stops calling the catalog-first title scan, the phrase agent, and the naming agent. `title_queries`, `title_is_close`, and `title_in_hits` are not used to choose a search or a card. The author's-newest path is the same tool loop. The cutoff note is not appended. Open Library does not replace the model's choice with a different record chosen only by year.

`evals/run_finder.py` calls this agent. The saved cases are not rerun in this change.

## Calls

- Ten Open Library documents per tool call, with subjects from the search document and no description fetch until a card is kept. The subjects are there so the model can use a clue the member gave, without a second request per hit.
- The limit lives in `app/rules`, default 5, and `SEARCH_STEP_LIMIT` in the environment overrides it. The agent run passes that number as `tool_calls_limit`.
- The final membership check compares title and author, case-insensitively, to records the Open Library tool returned this turn.
- When the model kept at least one card, the reply names only those cards. A reply that names another book is replaced by one that names the cards. When it kept none, the page uses the existing ask-for-more lines, one for find and one for suggest.
