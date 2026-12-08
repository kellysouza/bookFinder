# Reflection

## What happened

The moment I remember most is when my book finder suggested *Wolf Tower* by Tanith Lee, but the book was actually Garth Nix's *The Seventh Tower*. My partner has been trying to figure out one book for years, so I typed his memory into the live site, the way a club member would: a children's or YA book from about the 1990s, levels of magic tied to the colors of gems, a tower whose levels were those colors, and a main character who falls to the earth. The finder offered *Wolf Tower* as a candidate and said: "It is a YA fantasy, and one web discussion describes a tiered tower where each level corresponds to a color with magic tied to rank."

I believed it at first. My partner was really excited and ran over, and we started reading about the book online. It didn't match, and that was a bummer. I asked the finder, "do you have a source for this?" It replied with its canned line, "I don't have a book that fits that yet." Then I realized that line about the web discussion sounded like a quote. I googled it and found the page it came from, a Stack Exchange question. The answers on that page name *The Seventh Tower* by Garth Nix. The search had found the right page, but the finder credited it to the wrong book.

I spotted the problem in the reply, not in the logs. Then the coding agent replayed my conversation on my Mac with the new Logfire logs, and they showed why. The finder gave the model only the short snippet a search engine shows for each web page. On that page the snippet was the question, and the answer naming *The Seventh Tower* was about 4,000 characters further down. The model had read a description of the book and attached it to a guess.

The coding agent made the fixes. The model now reads the text of the top three pages, not only the snippets, and may search again. It is told that on a question page the book is the one the answers name. When it has no new book to suggest, the page now shows the model's own reply instead of the canned line, so a question about the source gets an answer. It also turned his memory into evaluation case 17.

My part was catching the mistake, tracing the source, and pushing for citations. The finder shows each suggested book as a card with its title, author, and summary. I asked that a card link the web page that led to it, and that one page with several good answers could give several cards. Then I tested the live site again. *The Fall*, the first book of *The Seventh Tower*, came back on my first message. But the card had no "Found via" link. The check only kept a link when the model copied the exact address, so the agent fixed that. Then the card linked a Collider ranking of 1990s books that never mentions it, and I caught that too. Now a page is linked only when it names the book, by the author's full name or by the title with the author's surname.

## What I learned

I learned two lessons about sources that I would carry into any app I build next with a coding agent.

The first is that a search engine snippet is not the result. The snippet for the Stack Exchange page was only the question, and the answer naming *The Seventh Tower* was further down the page. The model read the question and attached it to its own guess. Next time I would have the agent go into the page from the start and read the actual result, not stop at the snippet.

The second is to link to the specific page, not just the site. The model often cited only "scifi.stackexchange.com," and with just the site the detail is lost: no one can check which page, or which answer, the claim came from. Next time I would have the app keep the exact page that backs each claim and link that page, and check that the page really names the book before showing it. I would also click through those links by hand early, with real input, and turn any wrong one into an evaluation case.

I feel ready to do that checking myself: trying the app with real, messy input, noticing when an answer is wrong, tracing a claim back to its source, as when I googled the quoted line to find its page, and deciding what the fix should be. I also feel ready to review the coding agent's pull requests and settle a merge conflict. Where I would still want help is checking citations at scale. I can click through a few by hand, but I'd like help knowing how much spot-checking is enough, both for citations and for the second model that grades my evaluation replies, as the app changes.
