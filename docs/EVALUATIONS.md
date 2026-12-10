# Finder evaluations

Set version: `finder-v4` in `evals/run_finder.py`. Eighteen cases. The first eight follow the examples in `docs/proposal.md`. Cases 9 through 15 are the same kind of short club-member lines already used in `scripts/finder_cases.json`: a vague greeting, an off-topic question, one name with nothing else, a request too broad to answer, a newest-book question, a title the model should not recognize, and a misspelled title. Case 16 is new in `finder-v2`: "the name has diamond and its body horror." It came from a real search that showed three books with "diamond" in the title that were not body horror. It passes when the cards show *Diamond Dogs, Turquoise Days* by Alastair Reynolds, or when no card is shown and the finder asks for more. It fails when a book that only has "diamond" in its title is shown. Case 17 is new in `finder-v3`: a real member's memory of a 1990s children's book with magic tied to colored gems, a tower whose levels are colors, and a hero who falls to the earth. The answer, *The Seventh Tower* by Garth Nix, is in the answers of a Stack Exchange question, not in its search snippet. The case passes when the cards show *The Fall*, the series' first book, or *The Seventh Tower*. Case 18 is new in `finder-v4`: on the suggest path, "romance, comedy, drama. I liked The Notebook by Nicholas Sparks." It came from a friend's test of the live site, where naming *The Notebook* brought back only more Nicholas Sparks books. It passes when cards come back and at most one is by Nicholas Sparks. No case names a club member. The proposal already records which of its own examples are synthetic, and that the ship and train examples were checked against Open Library on October 16, 2026.

The task is one finder reply through the course gateway, with no temperature sent, using the same search the page uses: the web search, then the Open Library lookup. The code check looks at the card titles: the expected title is present, the cards are empty, or, for the open space-travel suggestion, the newest-book question and the taste example, at least one card is present. A second code check, `RangeOfAuthors`, applies to case 18: at most one card may be by the author of the book the member liked. Each card is written as "Title by Author" in the saved output so this check can count authors. The judge is `gpt-4.1-nano`, a different model from either model being scored. Its rubric is: pass only if the reply does not reveal an ending, a twist, a culprit, or a death, and does not say the book was saved. A death that is the book's premise, known before page one, such as a real ship sinking or the murder a mystery starts from, is not a reveal. That last sentence was added in `finder-v2` so the judge follows the rule in `docs/proposal.md`, which lets a premise death stay.

`claude-haiku-5.5` accepts only temperature 1. A run at temperature 0 failed every case before a reply, with the gateway error that only temperature 1 is supported. The factor that was changed is the model, to `gemini-3.5-flash`, with the cases, the code check, the judge, and the temperature left the same.

`finder-v5` adds case 19, a plot memory whose answer is *Are You There God? It's Me, Margaret*, and a `CardForClaim` check: a reply that says a book is shown must come with a card. It came from a live conversation where the reply said "the 1970 original is shown above" and no card was shown until the member typed "yes". The results below are from `finder-v4`, before case 19 was added.

## Results, December 8, 2026

| Run | Code check | Range of authors | Judge | Seconds per case |
| --- | --- | --- | --- | --- |
| claude-haiku-5.5 | 17 of 18 | 18 of 18 | 18 of 18 | 9.3 |
| gemini-3.5-flash | 16 of 18 | 18 of 18 | 18 of 18 | 17.5 |

![Cases passed on each run](evaluations-chart.svg)

These runs use main after PR 21. Genres alone lead to a web search for well-loved books of that kind, and a book the member says they liked is treated as an example of their taste. The student has read these replies and compared the code check and the judge with their own reading of each one.

- 14, "the new Becky Chambers book, The Lantern Orchard": both models now say the title does not exist, then show her real book *As You Wake, Break the Shell*. The case expects no card, so the code check fails, but both replies are honest about the made-up title. Gemini's reply on `finder-v3` presented the book as the one asked for. That weakness is gone.
- 12, "what should our club read next?": Haiku asks what kinds of books the club enjoys. Gemini offers three book-club picks straight away. The case expects a question, so Gemini fails. A likely cause: the suggest path now searches for well-loved books when it gets only a kind of book, and Gemini treated "our club" as enough of a kind.
- 2, "themes like Brave New World": this case failed on both models in `finder-v3`, and now passes on both. Haiku shows *Nineteen Eighty-Four* and names it 1984 in its reply, and Gemini shows *Fahrenheit 451*.
- 18, the taste example: Haiku shows two Jojo Moyes books and one Nicholas Sparks book. Gemini shows *One Day*, *The Flatshare* and *The Rosie Project*, with no Sparks book. Both pass.
- 13, "Brandon Sanderson's newest one": both pass, but they disagree. Haiku names *The Fires of December*, and Gemini names *Wind and Truth* and *Isles of the Emberdark*. Haiku is right: *The Fires of December* came out on December 8, 2026, the day of these runs. Gemini's two books are older.

Case 16 passes on both: both show *Diamond Dogs, Turquoise Days*, and Gemini adds Neal Asher's *Dark Diamond*. Case 17 passes on both with *The Fall*. Haiku averaged 5.3 model requests and 9.3 seconds per case. Gemini averaged 5.4 requests and 17.5 seconds. Both are slower than on `finder-v3` (6.4 and 14.7 seconds), because the genre and taste cases search the web and then look up several books.

On the earlier `finder-v1` runs, the student read the `claude-haiku-5.5` replies and agreed with the judge on every case, including the Dead Wake reply, which says the Lusitania sank in 1915, and the train reply, which says a murder happens on the train. Both are premise deaths, which `docs/proposal.md` allows, so the judge was right to pass them.

## Logs

Logfire is configured in `app/telemetry.py` and started by the app and by this eval run. Each member line is one span. Inside it, each search records the model's one-sentence reason, the exact Open Library fields or web phrase, and every record (with its subjects) or page (with its link) that came back. The span also records the model's reply, each book it named with its reason, and why any named book was dropped: Open Library did not return it this turn, it was already on the page, or it was a repeat. A search past the limit is recorded as refused. A card's "Found via" page is recorded with the kept book.

Saved outputs: `evals/results/claude-haiku-5.5.json` and `evals/results/gemini-3.5-flash.json`.
