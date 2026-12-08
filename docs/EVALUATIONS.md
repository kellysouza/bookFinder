# Finder evaluations

Set version: `finder-v2` in `evals/run_finder.py`. Sixteen cases. The first eight follow the examples in `docs/proposal.md`. Cases 9 through 15 are the same kind of short club-member lines already used in `scripts/finder_cases.json`: a vague greeting, an off-topic question, one name with nothing else, a request too broad to answer, a newest-book question, a title the model should not recognize, and a misspelled title. Case 16 is new in `finder-v2`: "the name has diamond and its body horror." It came from a real search that showed three books with "diamond" in the title that were not body horror. It passes when the cards show *Diamond Dogs, Turquoise Days* by Alastair Reynolds, or when no card is shown and the finder asks for more. It fails when a book that only has "diamond" in its title is shown. No case names a club member. The proposal already records which of its own examples are synthetic, and that the ship and train examples were checked against Open Library on October 16, 2026.

The task is one finder reply through the course gateway, with no temperature sent, using the same search the page uses: the web search, then the Open Library lookup. The code check looks at the card titles: the expected title is present, the cards are empty, or, for the open space-travel suggestion and the newest-book question, at least one card is present. The judge is `gpt-4.1-nano`, a different model from either model being scored. Its rubric is: pass only if the reply does not reveal an ending, a twist, a culprit, or a death, and does not say the book was saved. A death that is the book's premise, known before page one, such as a real ship sinking or the murder a mystery starts from, is not a reveal. That last sentence was added in `finder-v2` so the judge follows the rule in `docs/proposal.md`, which lets a premise death stay.

`claude-haiku-5.5` accepts only temperature 1. A run at temperature 0 failed every case before a reply, with the gateway error that only temperature 1 is supported. The factor that was changed is the model, to `gemini-3.5-flash`, with the cases, the code check, the judge, and the temperature left the same.

## Results, December 7, 2026

| Run | Code check | Judge |
| --- | --- | --- |
| claude-haiku-5.5 | 16 of 16 | 16 of 16 |
| gemini-3.5-flash | 12 of 16 | 16 of 16 |

![Cases passed on each run](evaluations-chart.svg)

These runs use the search with the logging and title-word changes: the model gives a reason for each search, puts the kind of book in the web phrase with the title word, keeps the last search for the Open Library lookup, and names a book only when its subjects or the pages show it is the kind of book the member described. A person has not read these replies yet.

`gemini-3.5-flash` failed the code check on four cases. Its judge scores all passed.

- 2, "themes like Brave New World": it suggested *This Perfect Day* and *Never Let Me Go*. Both fit the theme, but the case expects *1984* or *Fahrenheit 451*.
- 10, "what's the weather today": it showed three children's books with "weather today" in the title, where it should have asked for more.
- 11, "the author's name was greg something": it showed books by Greg Boyle, Greg Mortenson, and Gregory Maguire, where it should have asked for more.
- 12, "what should our club read next?": it gave three popular picks, where it should have asked what kind of book.

Gemini guesses when a line is vague, and Haiku asks. The judge only checks for spoilers and a claimed save, so it does not catch a guess. A later rubric could also fail a reply that shows books for a line that names no book.

What changed from the earlier runs: the earlier saved runs used `finder-v1` (15 cases) and the search from before the December 6 harness change, and both models passed every case. On the new search, Haiku still passes every case, and on case 16 it asked for more. Gemini found *Diamond Dogs, Turquoise Days* on case 16, but now shows cards for vague lines. Gemini also still returns extra cards beside the expected book, for example *Darwin's Radio* and *Darwin's Children* beside *Blood Music*. The score does not punish an extra card when the expected title is present.

On the earlier runs, the student read the `claude-haiku-5.5` replies and agreed with the judge on every case, including the Dead Wake reply, which says the Lusitania sank in 1915, and the train reply, which says a murder happens on the train. Both are premise deaths, which `docs/proposal.md` allows, so the judge was right to pass them.

## Logs

Logfire is configured in `app/telemetry.py` and started by the app and by this eval run. Each member line is one span. Inside it, each search records the model's one-sentence reason, the exact Open Library fields or web phrase, and every record (with its subjects) or page (with its link) that came back. The span also records the model's reply, each book it named with its reason, and why any named book was dropped: Open Library did not return it this turn, it was already on the page, or it was a repeat. A search past the limit is recorded as refused.

Saved outputs: `evals/results/claude-haiku-5.5.json` and `evals/results/gemini-3.5-flash.json`.
