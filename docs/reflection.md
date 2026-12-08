# Reflection

## What happened

My book club's Add a Book form only finds a book when the member already types something close to its title or author. I set out to build a finder where a member can describe a book from memory, or name a kind of book they like, and get up to three real books from Open Library to nominate.

The first version made three fixed model calls. On December 6 I replaced it with one agent that chooses between a web search and an Open Library lookup, up to five searches, and keeps only books Open Library returned on that turn. The web search is on purpose: a plot memory rarely holds a title, and the web turns it into one.

The clearest failure came from a real memory: a 1990s children's book with magic gems and a tower whose levels are colors. The finder credited a Stack Exchange answer to *Wolf Tower*. It had only read the search snippets, and the snippet was the question, not the answer. Now it reads the text of the top pages, searches again when the first pass is thin, and links a "Found via" page only when that page names the book. It now finds *The Fall* by Garth Nix, and that memory is an evaluation case.

A friend tried the live site and found problems my cases had not. Asking for genres alone, or naming a book they liked as an example of their taste, gave poor suggestions; now a liked book means "more like this, by other authors." When no book was kept, the page showed a canned "I don't have a book" reply even when the model had asked a good question; now the model's own reply is shown. A nomination now starts with an empty description, so it is the member's own words and the AI summary is only a reference.

The final evaluation on [CASES] cases: claude-haiku-5.5 passed [X] of [N] on the code check and [Y] on the judge; gemini-3.5-flash passed [X] and [Y]. [EVAL NUMBERS TO FILL IN] My first run failed every case before a reply, because claude-haiku-5.5 accepts only temperature 1. The error named the parameter, so I changed the model instead of the temperature.

Scope kept growing. I parked the link to the voting app and showing books Open Library lacks as "unconfirmed," so I could finish what the course asks for.

## What I learned

Read the provider error before changing a prompt or a score. A setting the model rejects is not a result.

A snippet is not a source. The model sounded sure about *Wolf Tower* because nothing made it check. A link is only worth showing when the page actually names the book.

Real people find what my cases miss. Seventeen cases passed, and a friend still broke the suggest path in a few minutes. [ASK: fair to say?]

I spotted the tower bug by reading the reply, not the logs. The logs, which record each search's reason and what came back, then showed why: the model had only the question from the snippet. Reading the replies finds a problem; the logs explain it.

A judge is only as good as its rubric. When I read the replies it passed, the deaths were premises my own spec allows, so the fix was the rubric, not the judge. Counting whether the expected title showed up does not need a judge. Deciding when a judge is wrong still needs a person to read the replies.

Writing each decision into docs/proposal.md kept the coding agent and me building the same thing. [ASK: did working from the spec feel that way to you?]

## What I would build next

Connect the voting app so a member can look up a book the club already nominated or the last winner. Show a book Open Library lacks as "unconfirmed," linked to the page that named it. Let a member run several searches at once in tabs.

## Where I still want help

[ASK: where do you want help? My guesses:] How to evaluate open-ended suggestions, since "themes like Brave New World" has many right answers and my expected list was too narrow. How to tell when an LLM judge can be trusted without reading every reply. How to weigh cost and speed between models: Haiku answered in about 6 seconds and Gemini in about 15.
