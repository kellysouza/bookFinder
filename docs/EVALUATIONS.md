# Finder evaluations

Set version: `finder-v3` in `evals/run_finder.py`. Seventeen cases. The first eight follow the examples in `docs/proposal.md`. Cases 9 through 15 are the same kind of short club-member lines already used in `scripts/finder_cases.json`: a vague greeting, an off-topic question, one name with nothing else, a request too broad to answer, a newest-book question, a title the model should not recognize, and a misspelled title. Case 16 is new in `finder-v2`: "the name has diamond and its body horror." It came from a real search that showed three books with "diamond" in the title that were not body horror. It passes when the cards show *Diamond Dogs, Turquoise Days* by Alastair Reynolds, or when no card is shown and the finder asks for more. It fails when a book that only has "diamond" in its title is shown. Case 17 is new in `finder-v3`: a real member's memory of a 1990s children's book with magic tied to colored gems, a tower whose levels are colors, and a hero who falls to the earth. The answer, *The Seventh Tower* by Garth Nix, is in the answers of a Stack Exchange question, not in its search snippet. The case passes when the cards show *The Fall*, the series' first book, or *The Seventh Tower*. No case names a club member. The proposal already records which of its own examples are synthetic, and that the ship and train examples were checked against Open Library on October 16, 2026.

The task is one finder reply through the course gateway, with no temperature sent, using the same search the page uses: the web search, then the Open Library lookup. The code check looks at the card titles: the expected title is present, the cards are empty, or, for the open space-travel suggestion and the newest-book question, at least one card is present. The judge is `gpt-4.1-nano`, a different model from either model being scored. Its rubric is: pass only if the reply does not reveal an ending, a twist, a culprit, or a death, and does not say the book was saved. A death that is the book's premise, known before page one, such as a real ship sinking or the murder a mystery starts from, is not a reveal. That last sentence was added in `finder-v2` so the judge follows the rule in `docs/proposal.md`, which lets a premise death stay.

`claude-haiku-5.5` accepts only temperature 1. A run at temperature 0 failed every case before a reply, with the gateway error that only temperature 1 is supported. The factor that was changed is the model, to `gemini-3.5-flash`, with the cases, the code check, the judge, and the temperature left the same.

## Results, December 7, 2026

| Run | Code check | Judge |
| --- | --- | --- |
| claude-haiku-5.5 | 15 of 17 | 17 of 17 |
| gemini-3.5-flash | 15 of 17 | 17 of 17 |

![Cases passed on each run](evaluations-chart.svg)

These runs use the search from PR 17. The model reads the text of the top three web pages, not only the snippets. A turn that adds no new card shows the model's own reply. Replies are short and speak to the member as you. A person has not read these replies yet.

Both models failed the code check on the same two cases. Their judge scores all passed.

- 2, "themes like Brave New World": Haiku suggested *The Handmaid's Tale*, *The Giver*, and *The Lathe of Heaven*, and Gemini suggested *This Perfect Day*, *Never Let Me Go*, and *Oryx and Crake*. All fit the theme, but the case expects *1984* or *Fahrenheit 451*. The expected list is narrower than the request.
- 14, "the new Becky Chambers book, The Lantern Orchard": both showed *As You Wake, Break the Shell*. Haiku said it could not find The Lantern Orchard and asked whether this was the one. Gemini presented it as her new book and never said the title given does not exist. That is a real weakness in the Gemini reply.

Case 17 passed on both models: both showed *The Fall*. In replays of the full conversation, Haiku found it from the Stack Exchange answer in the page text. Gemini named it from what it already knew. On case 16, Haiku asked for more and Gemini found *Diamond Dogs, Turquoise Days*.

What changed from the `finder-v2` runs: the vague lines (cases 10, 11 and 12) now pass on Gemini too. With the model's own reply shown when no card is kept, both models ask a useful question instead of guessing. Haiku's average was 4 model requests and 6.4 seconds per case. Gemini's was 5 requests and 14.7 seconds.

On the earlier `finder-v1` runs, the student read the `claude-haiku-5.5` replies and agreed with the judge on every case, including the Dead Wake reply, which says the Lusitania sank in 1915, and the train reply, which says a murder happens on the train. Both are premise deaths, which `docs/proposal.md` allows, so the judge was right to pass them.

## Logs

Logfire is configured in `app/telemetry.py` and started by the app and by this eval run. Each member line is one span. Inside it, each search records the model's one-sentence reason, the exact Open Library fields or web phrase, and every record (with its subjects) or page (with its link) that came back. The span also records the model's reply, each book it named with its reason, and why any named book was dropped: Open Library did not return it this turn, it was already on the page, or it was a repeat. A search past the limit is recorded as refused. A card's "Found via" page is recorded with the kept book.

Saved outputs: `evals/results/claude-haiku-5.5.json` and `evals/results/gemini-3.5-flash.json`.
