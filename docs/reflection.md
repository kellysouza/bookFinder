# Reflection

## What happened

My book club's Add a Book form only finds a book when the member already types something close to its title or author. On October 22 I wrote the proposal: a finder where a member can describe a book from memory, or name a kind of book they like, and get up to three real books from Open Library to nominate. That day I also set up the skeleton, the GitHub checks, and the first rule, test first: no save while nominations are closed. My first model call, made with Cursor, was never merged. On November 1 I added rules for the coding agent: docs/proposal.md is the spec, and each decision is written into it. The proposal has changed 29 times since.

In November the finder took shape. Members choose "I have one in mind" or "I need help coming up with one" and then chat. Books are confirmed in Open Library, saved to Postgres, and the saved nominations can be searched by meaning with pgvector. The first design used three fixed model calls, and the model named books from memory. Asking for a "space romance" got famous science fiction, and a plot memory never reached a title Open Library could find. So I added a Tavily web search on November 27, first for suggest and then for find, to turn a vague memory into a title and author. The first evaluation also went wrong. Every case failed before a reply, because claude-haiku-5.5 accepts only temperature 1. The error named the parameter, so I changed the model instead.

On December 6 I replaced the three calls with one agent. It chooses between the web and Open Library, makes up to five searches, and keeps only books Open Library returned on that turn. December 7 went to testing it on real memories. A 1990s children's book with magic gems and a tower of colored levels got credited to *Wolf Tower* from a Stack Exchange page. The finder had read only the snippet, and the snippet was the question, not the answer. Now it reads the top pages, searches again, and links a "Found via" page only when that page names the book. It finds *The Fall* by Garth Nix. A friend tried the live site and found weak suggestions for genres alone and for a book named as an example of their taste. Nominations now start empty, so the description is in the member's own words. The final evaluation on [CASES] cases: Haiku [X] of [N] on the code check and [Y] on the judge, Gemini [X] and [Y]. [EVAL NUMBERS TO FILL IN]

Scope kept growing. I parked the link to the voting app and showing books Open Library lacks as "unconfirmed," so I could finish what the course asks for.

## What I learned

Read the provider error before changing a prompt or a score. A setting the model rejects is not a result.

A snippet is not a source. A link is only worth showing when the page actually names the book.

Real people find what my cases miss. My cases mostly passed, and a friend still found weak spots.

I spotted the tower bug by reading the reply, not the logs. The logs, which record each search's reason and what came back, then showed why: the model had only the question from the snippet.

A judge is only as good as its rubric. When I read the replies it passed, the deaths were premises my own spec allows, so the fix was the rubric, not the judge. Counting whether the expected title showed up does not need a judge. Deciding when a judge is wrong still needs a person to read the replies.

Writing each decision into docs/proposal.md kept the coding agent and me building the same thing.

## What I would build next

Connect the voting app, so a member can look up past nominations and winners. Show a book Open Library lacks as "unconfirmed," linked to the page that named it. Let a member run several searches at once in tabs.

## Where I still want help

I would still like help with three things. The first is evaluating open-ended suggestions: "themes like Brave New World" has many right answers, and my expected list was too narrow. The second is knowing when an LLM judge can be trusted without reading every reply. The third is weighing cost and speed between models, since Haiku answered in about 6 seconds and Gemini in about 15.
