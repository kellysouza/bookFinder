# Find uses the same web search

> **Superseded on web search.** This design searched the web on every member line. `docs/proposal.md` now decides it: the model chooses which tool to call, and the web search is for a thin clue. Follow the proposal, and do not restore a web search on every line.

## Intent

A member who has one book in mind can describe it from memory. The model's book knowledge stops at a cutoff, so that description is searched on the web before any card is named. Find uses the search suggest already uses.

## Goals

- Both buttons search the web on every member line.
- The model may name only a title that appears in those pages.
- Open Library still supplies the card.
- Find shows one card when the pages clearly support one book, and up to three when several are equally likely.
- The cutoff note is not added to the reply. The web search is the source of a newest book, not the model's memory.

## Non-goals

- No second search client and no second catalog lookup.
- The summary call does not search the web.
- The saved evaluation replies are not rerun. They call the old find agent and do not search the web.
- The member sees the search phrase in the status line. The member still does not see the links or the snippets.

## Anti-goals

- A find names a book from the model's memory when that title is absent from the pages.
- A find shows more than three cards.
- The reply tells the member that book knowledge stops at a cutoff.

## Constraints

- Tests use `TestModel` and the fake search. They do not call Tavily or a live model.
- One find spends one Tavily credit, the same as one suggestion.
- `docs/proposal.md` is updated in the same change: find names books from web pages, then Open Library confirms them. The newest-book section no longer says the cutoff note appears, and it no longer says that lookup skips the web.

## Approaches

1. **One shared search.** Both buttons call the suggestion flow. The path changes the phrase and how many books the model returns. A half-remembered clue can still match more than one book. Chosen, because a second copy of the same search would drift, and the page already allows three cards on find.
2. **One card on find.** The same search, stopping after the first book Open Library confirms. Set aside because a vague memory can match several books with equal support.

## The flow

The member's path, from the first choice through a saved nomination:

```mermaid
flowchart TD
  open[Member opens the finder] --> choice{Find or suggest}
  choice -->|I have one in mind| recall[Types what they remember]
  choice -->|I need ideas| kind[Types a kind of book]
  recall --> phrase[Model writes one search phrase]
  kind --> phrase
  phrase --> web[Web search returns pages]
  web --> hit{A title is on those pages?}
  hit -->|No| more[Ask for more. No cards]
  hit -->|Yes| name[Model keeps one title when one is clear, up to three when several are equally likely]
  name --> library[Open Library confirms each title and stops at three]
  library --> cards[Cards show title, author, and a jacket summary]
  cards --> next{What the member does next}
  next -->|Types another line| phrase
  next -->|Selects a card| form[That summary fills the nomination form]
  form --> edit[Member can edit the summary]
  edit --> save[Save]
  save --> list[The nomination is stored and can be searched later]
```

A follow-up writes a new phrase from every member line so far and replaces the cards. The model names titles that appear on the pages. It does not take the first three links.

Find, for each member line, runs the suggestion flow.

1. The phrase call reads every member line. On find it searches for the book the member is describing. On suggest it searches for books of that kind. Books already on the page are still listed so the next search looks for others.
2. Tavily returns up to eight hits. The naming call receives those hits. On find it returns one book when the pages clearly support one, and up to three when several are equally likely. On suggest it still returns up to three that the pages support. There is no separate certainty score. Certainty is how many titles the model keeps.
3. A title absent from the hits is dropped. Open Library confirms the rest, in order, and stops at three.
4. The reply is chosen after that count, the way a suggestion reply is chosen now. No cards asks for more. A draft that states exactly the number of cards is kept. Any other draft says some books could be nominated, without a number.
5. The cutoff note is not appended. Asking for an author's newest book is a web search for that book. Open Library confirms the title the pages support. It does not replace that title with a different record chosen only by year.

The old find agent stays in the code for the saved evaluations. The page does not call it.
