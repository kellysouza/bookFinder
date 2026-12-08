# Reflection

## What happened

The moment I remember most is when my book finder suggested *Wolf Tower* by Tanith Lee, but the book was actually Garth Nix's *The Seventh Tower*. My partner has been trying to figure out one book for years, so I typed his memory into the live site, the way a club member would: a children's or YA book from about the 1990s, levels of magic tied to the colors of gems, a tower whose levels were those colors, and a main character who falls to the earth. The finder offered *Wolf Tower* as a candidate and said: "It is a YA fantasy, and one web discussion describes a tiered tower where each level corresponds to a color with magic tied to rank."

I believed it at first. My partner was really excited and ran over, and we started reading about the book online. It didn't match, and that was a bummer. I asked the finder, "do you have a source for this?" It replied with its canned line, "I don't have a book that fits that yet." Then I realized that line about the web discussion sounded like a quote. I googled it and found the page it came from, a Stack Exchange question. The answers on that page name *The Seventh Tower* by Garth Nix. The search had found the right page, but the finder credited it to the wrong book.

I spotted the problem in the reply, not in the logs. Then the coding agent replayed my conversation on my Mac with the new Logfire spans, and the logs showed why. The finder gave the model only a short snippet of each web page. On that page the snippet was the question, and the answer naming *The Seventh Tower* was about 4,000 characters further down. The model had read a description of the book and attached it to a guess.

The coding agent made the fixes. The model now reads the text of the top three pages, not only the snippets, and may search again. It is told that on a question page the book is the one the answers name. A turn with no new card now shows the model's own reply instead of the canned line, so a source question gets an answer. It also turned his memory into evaluation case 17.

My part was catching the mistake, tracing the source, and pushing for citations. I asked that a card show the page that led to it, and that one page with several good answers could give several cards. Then I tested the live site again. *The Fall*, the first book of *The Seventh Tower*, came back on my first message. But the card had no "Found via" link. The check only kept a link when the model copied the exact address, so the agent fixed that. Then the card linked a Collider ranking of 1990s books that never mentions it, and I caught that too. Now a page is linked only when it names the book, by the author's full name or by the title with the author's surname.

## What I learned

Next I want to use a coding agent to tie this finder into my real book club app, so a nominated book goes straight into the club's actual vote. From this project I would reuse a few habits there. Ask the app for its source, and check a claim against the page it came from. Log the model's reason for each search and what came back, so I can see why it went wrong and not just that it did. Turn each real failure into an evaluation case, so it stays fixed. Write each decision into the spec, so the agent and I build the same thing.

I feel ready to handle the testing myself: trying the app with real, messy input, noticing when an answer is wrong, tracing a claim back to its source, as when I googled the quoted line to find its page, and deciding what the fix should be. I also feel ready to review the agent's pull requests and settle a merge conflict.

I would still like help with three things. The first is evaluating open-ended suggestions: "themes like Brave New World" has many right answers, and my expected list was too narrow. The second is my evaluation's grader, a second model that checks each finder reply for spoilers: I don't yet know how to tell when its passes can be trusted without reading every reply myself. The third is weighing cost and speed between models, since in my last evaluation Haiku took about 9 seconds a case and Gemini about 18, and Haiku passed 17 of 18 cases to Gemini's 16.
