# Reflection

## What happened

My partner has been trying to figure out one book for years. So we typed his description into my book finder on the live site, the way a club member would: a children's or YA book from about the 1990s, levels of magic tied to the colors of gems, a tower whose levels were those colors, and a main character who falls to the earth. The finder suggested *Wolf Tower* by Tanith Lee and cited a source for it. It said: "It is a YA fantasy, and one web discussion describes a tiered tower where each level corresponds to a color with magic tied to rank."

We believed it at first. My partner was really excited, and we started reading about the book online. It didn't match, and that was a bummer. Then I realized that line about the web discussion sounded like a quote. I googled it and found the page it came from, a Stack Exchange question. The answers on that page name *The Seventh Tower* by Garth Nix. The search had found the right page, but the finder credited it to the wrong book.

To find out why, I set up Logfire in my env file so the coding agent could replay our conversation on my Mac and read the logs, and it found the problem there. The finder gave the model only the short snippet a search engine shows for each web page. On that page the snippet was the question, and the answer naming *The Seventh Tower* was about 4,000 characters further down. The model had read a description of the book and attached it to a guess.

To fix it, the coding agent changed the finder so the model reads the text of the top three pages, not only the snippets, and may search again. It is told that on a question page the book is the one the answers name. It also turned his memory into evaluation case 17.

My part was catching the mistake, tracing the source, and pushing for citations. The finder shows each suggested book as a card with its title, author, and summary. I asked that a card link the web page that led to it, and that one page with several good answers could give several cards. Then I tested the live site again. *The Fall*, the first book of *The Seventh Tower*, came back on my first message.

## What I learned

I learned three lessons about sources that I would carry into any app I build next with a coding agent.

The first is that a search engine snippet is not the result. The snippet for the Stack Exchange page was only the question, and the answer naming *The Seventh Tower* was further down the page. The model read the question and attached it to its own guess. Next time I would have the agent go into the page from the start and read the actual result, not stop at the snippet.

The second is to link to the specific page, not just the site. The model often cited only "scifi.stackexchange.com," and with just the site the detail is lost: no one can check which page, or which answer, the claim came from. Next time I would have the app keep the exact page that backs each claim and link that page, and check that the page really names the book before showing it. I would also click through those links by hand early, with real input, and turn any wrong one into an evaluation case.

The third is that a model's own knowledge has a cutoff. I knew that in theory from the lessons, but it became concrete with one evaluation question: Brandon Sanderson's newest book. *The Fires of December* had just come out. Haiku found it on the web, and Gemini named two older books. That is the same reason the finder searches the web for plot memories instead of trusting what the model remembers, and why a person still has to check the answer.

I feel ready to do that checking myself: trying the app with real, messy input, noticing when an answer is wrong, tracing a claim back to its source, as when I googled the quoted line to find its page, and deciding what the fix should be. I also feel ready to review the coding agent's pull requests and settle a merge conflict. Where I would still want help is checking citations at scale. I can click through a few by hand, but I'd like help knowing how much spot-checking is enough, both for citations and for the second model that grades my evaluation replies, as the app changes.
