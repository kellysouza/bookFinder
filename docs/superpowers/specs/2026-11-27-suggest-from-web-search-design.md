# Suggest from a web search

> **Superseded on web search and the card source line.** This design searched the web first on every suggest line and kept the page silent about where a summary came from. `docs/proposal.md` now decides both: the model chooses which tool to call, and each card ends with a source line linking the Open Library record and saying where the summary came from. Follow the proposal, and do not remove the source line.

## Intent

A member who needs a suggestion types a kind of book, such as "space romance," and gets cards that are that kind. The model naming books from memory, then dropping some, produced the wrong books and a reply that counted books the page did not show.

On the suggest path, the finder searches the web for the member's words, asks the model to name candidate books that those results support, confirms each candidate in Open Library, and shows at most the first three that confirm. The reply is written after that count exists. The find path stays as it is: the model names the book from the conversation, and Open Library confirms that name.

## Goals

- "Space romance" returns romances set in space, in the order the web results support, not famous science fiction the model already knows.
- A card is shown only after Open Library confirms that title and author.
- The page shows at most three cards.
- The reply counts only the cards on the page. It never says three when one card is shown.
- The page still does not explain the search, the catalog, or where the summary came from.

## Non-goals

- The find path does not search the web.
- The nominations screen and its meaning search stay as they are.
- No new account, no browser, and no search box for the web. The member still types in the chat.
- The summary call does not search the web. An author's newest book does not search the web.
- The member does not see result links, snippets, or the name of the search.

## Anti-goals

- A book that does not appear in the web results is offered on the suggest path.
- A reply names a book that has no card, or names a count other than the number of cards.
- A failed search is described to the member as a web search, a catalog, or a model.

## Constraints

- `AGENTS.md`: routes stay in `app/main.py`. The web client is its own module. Rules that decide which candidates survive stay in plain Python, with no HTTP client and no model client.
- Tests never call a real model or the live web. They use `TestModel` and a fake search. `override_allow_model_requests(False)` stays.
- The search key is `TAVILY_API_KEY` in `.env`, and nowhere else. Tests never read it. Cloud Run and Secret Manager wait until that class. The key is one more secret to add then, beside the database URL and the model key.
- `ruff`, including the complexity limit, `mypy`, and `pytest` pass. No check is weakened.
- `docs/proposal.md` is updated in the same change: the suggest rows, the LLM role, the data sources, and the sentence that says version one does not search the web. Find, summary source, and newest-book stay without a web search.

## Approaches

1. **Web results, then the model, then Open Library.** Search the member's words, give the model those snippets, let it name candidates that the snippets support, confirm them in that order, and show the first three Open Library confirms. This matches the requested order. The model can still misread a snippet, and Open Library drops that name.
2. **Open Library text search only.** Search the catalog with the member's words and skip the web. It needs no new client, and it does not find a marketed kind of book the way a web search does. Rejected because the member asked for the web.
3. **A hosted web-search tool on the model.** The course notes describe web search as a tool on OpenAI's Responses API. This app calls Claude through an OpenAI-compatible gateway, and the installed agent library has no web-search tool. Rejected because it depends on a tool this gateway call does not have.
4. **DuckDuckGo's results page, with no key.** It returned real list pages from a home connection. DuckDuckGo often answers a Cloud Run address with a CAPTCHA instead of results, so the demo can show no cards. Rejected for the final setup.

The chosen approach is the first. The search client is Tavily, not a scraped page. Tavily's free account covers 1,000 basic searches a month and needs no credit card. A basic search returns titles, links, and a short extract. That is enough for a suggestion, and the call works from a container once the key is present.

## The flow

Suggest, for each member line:

1. The model reads every member line in the session, the current one and the earlier ones, and writes one short search phrase. The phrase keeps what the member asked for, clarifies it when the wording is vague, and makes clear that the results should be books or novels, so the search does not return movies or unrelated pages. There is no required template and no extra genre the member did not ask for. The member does not see the phrase. The server searches the web for that phrase.
2. The search returns up to eight hits. Each hit has a title, a URL, and a snippet. The page never shows these.
3. The model receives only those hits plus the conversation. It returns a reply draft and up to eight books, in the order the hits support them. Every book has to be supported by a hit. A book it is not sure of is absent.
4. A candidate whose title does not appear in any hit title or snippet is dropped before any catalog lookup. Open Library is asked for each remaining candidate, in that order, by title and author, using the lookup the finder already has. The first three confirmed records are the cards. Confirmation stops once three are kept.
5. Each kept card gets the summary it gets today, from the Open Library description when that description is usable.
6. The reply the member sees is chosen after step 4. It may mention only the kept books. If it states a count, that count is the number of cards. Otherwise the member sees "Here are some you could nominate." when at least one card is kept. When none are kept, the member sees the existing suggestion line that asks what else they want, and no cards.

Find is unchanged. The model names the book from the conversation, Open Library confirms that name, and there is no web search.

A follow-up message on suggest runs this again and clears the cards already on the page. The member added a clarification, so the previous cards do not stay. A book from the earlier list reappears only when this new search supports it and Open Library confirms it again.

When the web search returns nothing, or cannot be reached, the member sees the same suggestion line that asks for more, and the page has no cards. The search row stores "down" when the call fails and "nothing matched" when it returns no hits.

The reason on a card is one sentence about why the book fits. A reason that says the book does not fit still drops that book before the cards are counted.

## Search client

`app/websearch.py` fetches one query and returns hits. The production fetch is Tavily's basic search, `https://api.tavily.com/search`, with `TAVILY_API_KEY`. Each hit keeps the result title, the URL, and the content extract as the snippet. A missing key, a timeout, or a non-200 response is "down."

Tests pass a JSON fixture into the parser and a fake search into the finder. They do not call Tavily.

The query sent to the search is the model's short phrase, not the member's raw line and not a fixed pattern such as adding the word "novels." The code does not append a hidden genre.

## What the model is told

On suggest, one model call writes the search phrase before Tavily runs. A later call receives the hits and says the books must come from those hits, in the order the hits support them. It says the reply may mention only books on the returned list. The server still checks the count afterward, so a wrong number in the draft does not reach the page.

On find, the prompt is the one the app uses today, including the rule that a named kind of book has to be what the book is. Find does not receive web hits.

## What changes in the proposal

- Shown books on suggest come from the web results, then Open Library. The opening sentence that says every shown book is named from the model's own knowledge becomes true for find only.
- Suggest rows 2, 3, and 6 expect the books the web results support when Open Library also returns them.
- The LLM role describes this order for suggest.
- The data sources gain the web search, used only to find candidate books on suggest.
- "It does not search the web" comes out of **Outside version one**. Summary source and newest book still say they do not search the web.

## Calls

A confirmed book is still dropped when its title is not in the web hits. The model being told to use the hits is not the check. This keeps a book the model remembered from becoming a card.

A follow-up message clears the cards already showing. That includes a follow-up whose search fails or returns nothing. The member's clarification means those cards were not what they wanted.

## Left to the builder

- The Tavily request fields, as long as a fixture test locks the title, URL, and snippet from a basic-search response.
- How many hits to request, up to the cap of eight.
- The wording of the suggest prompt, as long as it obeys the rules above.
