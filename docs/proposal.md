# ICS 603 Final Project Proposal

## Project goal

A book finder that helps a book club member find a book they have in mind, or a book of a type they like, and add it to the shelf: a list of books members want.

## Intended user and problem

The user is a member of my book club nominating a book for the next meeting. I already run the club’s web app. Add a Book fills the nomination form from Open Library only when the title or author is close to what the member types. A partial title, a misspelled author, or a description of the book does not find it. The form cannot suggest a type of book. When a record is found, its description is often missing, in another language, or wrong, so a voter cannot tell the books apart.

Find means the member has one book in mind. They can use the finder to fill the form even when they already know the title and author. Suggest means they have no particular book, only a type. The member chooses which before typing: **I have one in mind** (find) or **I need help coming up with one** (suggest). Today’s search covers only find, and only when the title or author is already close.

## Example input

> author’s name was greg something, the title had bear in it, and it was biology science fiction

The book is *Blood Music* by Greg Bear. “Bear” is the author’s last name, not a word in the title. A title search for “bear” does not return it. The finder should search the author.

## Sample input set

Rows 1–3 and 6 are realistic examples I can share. Rows 4, 5, 7, and 8 are synthetic. Rows 4 and 8 were checked against Open Library on October 16, 2026. No input names a person.

Find and suggest use the same search. The model chooses which tool to call. The web search is for a thin clue, such as a word from the title, a subject, or a description, and is how it learns a real title and author. Open Library is the lookup once a title, an author, or both are known, and a subject is sent only with one of those. It may search again, up to five tool calls, or fewer when `SEARCH_STEP_LIMIT` says so. The last search is kept for Open Library: a web search in that slot is not sent, and the model is told to look up the book it means to name. A search past the limit is not sent; the model is told none are left and answers from the records it has. A book whose title lacks a word the member said is in the name is left out, unless that word is the author's name, as with *Blood Music* by Greg Bear. It keeps the records that fit the clue the member actually gave and leaves out a record that clue rules out. A title word is not enough on its own: when the member also says what kind of book it is, such as "the name has diamond and it's body horror," the web phrase carries both, and a record is kept only when its subjects or the pages show it is that kind of book. When none fits, find asks for more. A card is an Open Library record from this turn that the model kept. The model may name it with a subtitle Open Library left off, such as *Dead Wake: The Last Crossing of the Lusitania* for *Dead Wake*. The page shows at most three, each with title, author, and a jacket summary. The summary does not give the ending, the twist, or the culprit. It does not talk about itself or say that plot details are missing. A death that is the premise, such as the death of a planet, may stay. When the summary gives the ending away, the card stays and that summary is left empty for the member. The request does not fail. The reply names only the cards on the page. A reply that names another book, or that counts a different number of books, is replaced by one that names the cards. A book found before the search limit is still shown.

1. Realistic. Find. The example above. Expect *Blood Music*, Greg Bear, when the web results name it and Open Library returns it. If it does not, ask for more. Do not offer a different book that only has “bear” in the title.
2. Realistic. Suggest. “a book with themes like Brave New World.” Expect books about a controlled society, such as *1984* or *Fahrenheit 451*, when the web results support them and Open Library returns them. If none fit, ask for more.
3. Realistic. Suggest. “a sci-fi book by Aldous Huxley.” Expect *Brave New World* when the web results support it and Open Library returns it.
4. Synthetic, checked. Find. “a ship sinks, the author is erik larson.” Expect *Dead Wake*, Erik Larson, when the web results name it and Open Library returns it. Those words as typed return nothing from Open Library. A title-and-author search does.
5. Synthetic. Summary. Same input as row 8. If that record’s description is missing, not in English, or unusable, expect an editable English summary. It may say a murder happens on a train. It does not name the culprit. A usable description is still rewritten, not copied.
6. Realistic. Suggest. “a book about space travel with mystery and aliens.” Expect books the web results support and Open Library returns, or a request for more about the kind of book. That request does not ask for a title.
7. Synthetic. Find. “the martian.” Expect *The Martian*, Andy Weir, when the web results name it and Open Library returns it. This is the case where the member already knows the book and uses the finder to fill the form.
8. Synthetic, checked. Find. “agatha something, murder on a train.” Expect *Murder on the Orient Express*, Agatha Christie, when the web results name it and Open Library returns it.

## Expected result and value

The member sees up to three books, selects one, and gets title, author, and summary on the Add to shelf form. While the search runs, the wizard says what it is doing, in his voice: pondering the question, searching for the phrase it wrote, then how many books the cauldron reveals while it looks up the details. When no new status arrives for a few seconds, he says one of a fixed set of musings, such as "Hmm... something is coming into focus...", so a slow search still shows movement. It does not name the web search, the catalog, or the model. They can edit the summary. Page count comes from Open Library when it has one, and the form does not ask for it. Add to shelf puts the book on the shelf.

The check against today’s work: the Greg Bear scrap that Add a Book misses ends as *Blood Music* on that list, and a voter can use the summary without rewriting it.

## Big-picture sketch

The paper photos are not numbered. These are the screen areas. `?` marks an open question.

1. A chat. The member chooses find or suggest, then sends clues one line at a time. The conversation and the message box stay together. The book cards come next, and the Add to shelf form comes after the cards. The model replies to each line and keeps up to three likely books, updating them as clues arrive.
2. Up to three books selection returned to the user, or a request for more input. Each shows title, author, and  brief summary.
3. The member selects one book, or chooses Other, supplies more info and returns to the chat.
4. The agent writes the summary and presents it to the user for approval or iteration.
5. The description box starts with the card's summary, and the member keeps it or writes their own. A blank description is not saved. Title and author come from Open Library and are shown on the form. Page count is stored from Open Library when present and is not a field the member fills. The model does not invent it. `?` Where the plot comes from when Open Library’s description is unusable.
6. Agent writes the selected book info and agreed upon summary to the Add to shelf form. Choosing Choose this book scrolls that form into view.
7. User clicks Add to shelf, then the book is on the shelf. That list is its own screen, linked from the chat. It is not shown beside the conversation.

Both screens have an old video game look with a pixel font and muted colors. The finder is a wizard with a glowing staff and a cauldron. He stirs the cauldron while a search runs, and his replies come in parchment boxes. Only the page's own fixed lines and the status lines speak in his voice; the agent's replies are unchanged. The shelf is an endless wooden bookcase that scrolls sideways. Each book is a spine with its title running down it. Three gems sort it by title, author's surname, or newest, and choosing a spine pulls the book out to show its description and Delete. Search results keep their own order until a gem is chosen. Dark is the default, and a switch on both screens changes to a light theme and remembers the choice in that browser.

![Areas 1–2: one box, then up to three books or a request for more](sketches/02-finder-screen.jpg)

![Areas 3–4: select a book or Other, then edit or accept the summary](sketches/03-after-suggestion.jpg)

![Area 5: the Add to shelf form, then save](sketches/04-accept-and-save.jpg)

The next photo is a note of the goal, not a screen: find one book, or suggest one. The member chooses which before typing. The last photo is the existing nomination form. Today the member fills it by hand. Version one fills it from the finder. 

![Goal: find one book, or suggest a book by author or content](sketches/01-book-finder-goals.jpg)

![Today the form is filled by hand. Version one fills that same form.](sketches/05-current-vs-new.jpg)

## Workflow or component sketch

![Path from typed input to the shelf](sketches/06-workflow.png)

## Data source and access

There are two data sources. 

The first is Open Library, a public API with no key required. The finder searches it by the title and author of each book the model names, or with the member's words or the author's name when the model names none. Fields used: title, author, description, page count when present, and ISBN. Subjects may be read while a summary is written and are not stored.

The web search is Tavily's basic search, using `TAVILY_API_KEY` from the environment. The model chooses which tool to call. The web search is for a thin clue and is how it learns a real title and author. Open Library is the lookup once a title, an author, or both are known. It may call either tool more than once, up to the search step limit. Pages are not shown. A card is an Open Library record from this turn that the model kept. The model may name it with a subtitle Open Library left off, such as *Dead Wake: The Last Crossing of the Lusitania* for *Dead Wake*. The summary does not use this search. An author's newest book uses the same tools. Open Library does not replace the model's choice with a different record chosen only by year.

There is also a local database for this finder. It is Neon Postgres. The application reads its connection string from `DATABASE_URL` in the environment. Cloud Run connects as `bookfinder_app`. That login can read and insert, and it can update a session when the member adds a line. It cannot update any other table. It can delete only a nomination and that nomination's saved description, when the member deletes it from the shelf. Voting, accounts, and the club's older nominations stay in the voting app. This database is the search part only. 

Neither source is sensitive. 

## Up to three core features

1. An agent chat. The model searches Open Library and the web, in any order, and keeps the records from this turn that fit. The page shows at most three. Otherwise the reply asks for more information.
2. Book summary generation. 
3. The member selects a book, keeps the summary as the description or writes their own, and adds it to the shelf. Title, author, page count, and ISBN come from Open Library. The form shows title and author. Page count and ISBN are saved with the book and are not fields the member fills. The shelf shows the page count with the summary when Open Library had one.

## LLM role

The model is the brain, not the source of the book. One agent reads the path, the books already on the page, and the conversation. It chooses which tool to call. On the find path the member has one book in mind; on the suggest path the member wants ideas. When the member gives only kinds of books, such as "romance, comedy, drama," the model searches the web for well-loved books of that kind and looks up two or three that the pages name. On the suggest path, a book the member names as one they liked, such as *The Notebook* by Nicholas Sparks, is an example of their taste, not the answer: the model searches the web for books like it and offers similar books by a range of authors, with at most one by that book's author. The web search is for a thin clue, such as a word from the title, a subject, or a description, and is how it learns a real title and author. Open Library is the lookup once a title, an author, or both are known. A subject is sent only with a title or an author. It may call either tool again, up to the search step limit. A book whose title lacks a word the member said is in the name is left out. It keeps records from this turn that fit the member's own clue and leaves out a record that clue rules out. People nominate every kind of book. A subject counts only when the member gave it. Books already on the page are left out. Those cards stay on the page: a turn that brings no new card, such as the member saying "that's it," leaves the earlier cards in place so the member can still pick one. The member sees the words being searched in the status line, as in "Searching for YA space romance." The member does not see the snippets or the name of the tool. The web search asks for each page's plain text. The model reads the snippet of every page and, for the top three, up to 4,000 characters of the page's own prose, because a question page puts the answers that name the book after the question. When a web page led the model to a card, the card links that page, as in "Found via scifi.stackexchange.com." A page is linked only when the web search returned it on this turn and the page names the book, by the author's full name or by the title together with the author's surname. A title alone is not enough, because a short title such as *The Fall* appears on unrelated pages. Among those pages, the one the model gave comes first, by address or by site; otherwise the first page that names the book. When no returned page names the book, the card has no Found via link. A question page or forum thread often repeats the member's memory; the book is the one its answers name, and what a page says is tied only to the book that page names. When the member asks where something came from, the reply names the site; a page from an earlier turn is gone, so the model says so and may search again. When the member names a series, the first card is the series' first book, as a page from this turn names it. The finder says which book is first, second, or next in a series only when a web page from this turn says so; its memory of a series is not a source, because it once called another author's book the first of a series. A sentence states a series order only when it also names a series, such as a series, saga, trilogy, sequel, or prequel, so "her first novel" or "a great next book for your club" does not. A reply or reason that states a series order no page from this turn backs is sent back once, to search for the series in order or leave the order out; if the rewrite still states it, those sentences are removed. When the member says the finder got something wrong, it says plainly what was wrong, does not repeat it, and checks the fix with a search. A book Open Library did not return this turn is not a card. The page shows at most three. When at least one card is kept, the reply names only those cards. The model's title for a card still names that card when one title is the other with letters added at the end, as with *Hidden Empire* and Open Library's *Hidden Empires*, so a reply that names the card is not replaced by a bare "Here is" line. When the reply names a book as the answer, its card shows on the same turn. A reply that names a book Open Library returned this turn without putting it on a card, or that says a book is shown when no card is, is sent back once. If the rewrite still says a book is shown with no card, or the book it meant is dropped later, such as for a reason that says it does not fit, that sentence is removed. The reply speaks to the member as you, in two or three short sentences. It does not describe the searches, the tools, Open Library, subject tags, or what could not be confirmed, except to name a page's site when the member asks where something came from, and it does not name a book the member turned down. A card's reason is one sentence on why the book fits. A reply over 400 characters, or a reason over 200, is sent back once to be shortened. If the rewrite is still longer, it is shown. When the search limit is reached, the model answers from the records already returned, and a record found on an earlier search is still shown. When none are kept and the model named no book, its own reply is shown, so a follow-up such as "do you have a source for this?" gets an answer. When it named a book that was dropped, or wrote nothing, find asks for another detail and suggest asks for more about the kind of book. No endings, twists, culprits, or deaths. A reason that says the book does not fit is not shown as a card. Claude models are called through the gateway's Claude-style route so that the prompt is cached: one cache breakpoint follows the tools and the instructions, which never change, and automatic caching moves a second one to the end of the turn, so each search in a turn reads the searches before it from the cache. The instructions hold nothing that changes per request. Other models use the OpenAI-style route and ignore these settings. Each turn's log records its cache reads and writes.

Summary call, once per kept book. Input: title, author, the typed text, and the Open Library description. Output: the summary in the model’s own words, not a copy or a translation of Open Library. The summary is written to at most 500 characters and ends on a complete sentence. A longer one is sent back to be written again. It is not cut off after it is written. If the rewrite is still longer, that summary is shown. A sentence that talks about the summary, says the plot is missing or not included, or says the writer does not know the story, is left out. Page count is not an output of this call. When the Open Library description is usable, this call rewrites it. When it is not, the call may use what the model already knows. The card shows that one summary. It does not show the catalog description beside the summary. An empty summary stays empty until the member writes it. An idea is not stored as a book until Open Library confirms it.

## Data use

Look up Open Library by the title and author of the books the model names, or with the member's words or the author's name. Compare those records with the typed text and with titles this finder already saved. Do not look up votes, accounts, or the voting database.

## Saved records

This finder’s database keeps the search, not the vote. An idea the model names is not a book until Open Library confirms it. Books Open Library returns but the page never shows are not stored. Subjects are not stored.

- **Session:** one search conversation. It stores the member’s request. It has the searches run in that conversation and the books that were offered.
- **Search:** one tool call. Each Open Library or web call stores the words sent and how the call ended: books came back, nothing matched, or the call was rate-limiting or down. It belongs to one session. The trace groups one member line under one span and records the line, each call with the model's one-sentence reason for it, the exact Open Library fields or web phrase, every record or page that came back (Open Library records with their subjects), the model's reply, each book it named with its reason, and why any named book was dropped: not returned this turn, already on the page, or a repeat. The reply the member actually sees is logged too. When the app stops, as an old instance does during a deploy, buffered traces are sent first so the last turns are not lost. The stored search row does not copy that trace.
- **Work:** one book. It stores the Open Library title, page count when present, ISBN, and the Open Library description. The same book found again is the same work.
- **Author:** one person, one row for one Open Library spelling. Greg Bear on two books is one author. An author stays even if every book of theirs is deleted.
- **Authorship:** one author of one book. A book has one of these for each author. An author has one for each book. Deleting the book or the author deletes that connection. The other books and the author stay.
- **Offering:** one session showed one book, and the member picked it or rejected it. It always belongs to a session and a book. Deleting either one deletes the offering. Deleting a session does not delete the book.
- **Nomination:** created only on save. It points at one book, and at the session when that session still exists. It stores the description the member wrote and whether the post to the voting app succeeded. It does not copy the title, author, page count, or ISBN. Another nomination of the same book has its own description. Deleting the book deletes the nomination. Deleting the session leaves the nomination and clears the session, so the nomination still says which book was nominated. On screen a nomination is a book on the shelf. The member can delete it from the shelf after confirming. That removes the nomination and its saved description from search by meaning. The book, its Open Library description, and the session stay.

The voting app’s nomination gains a page-count field. That row is written only by the existing add-book save, and only while the meeting is accepting nominations. Other creates no nomination. A failed post stays on this finder’s nomination.

## Searchable text

The description the member saved, the Open Library description, and what the member typed. Those embeddings are written when the member saves, after the cards are shown. A search for a kind of book is a search by meaning over those descriptions, stored as embeddings with pgvector in this same database. It is not a match on an Open Library subject. On the shelf screen the member searches the books on the shelf. The box is labeled Search the shelf. It is not in the chat. A search of three or more letters also matches part of a title or an author name, ignoring case, so "greg" finds Blood Music by Greg Bear. Those books come first, then the books close in meaning, up to five books in all unless more than five match by title or author. After a search, a Clear and see all button empties the box and shows every book on the shelf again. A passage is stored once for one embedding model, with a hash of the model name, the text, and the place it came from. The search shows the matching book: its title, its page count when Open Library had one, and the description the member saved. A cosine similarity below 0.38 means nothing matched, and a book scoring more than 0.25 below the best match is not shown. Both were measured on the gateway's text-embedding-3-small vectors against the live shelf: the right book scored 0.394 to 0.738 and off-topic lines stayed under 0.14. Shelf books added straight to the database, such as the seed rows, get their descriptions embedded by `scripts/embed_shelf.py`.

## Human review

Add to shelf is the confirmation. Until then the member can edit the description, which starts as the card's summary; the member keeps it or rewrites it. When the card has no summary, the box starts empty. A blank description is rejected with "Write a sentence or two in your own words about why you want to read it." and nothing is saved. After it is saved, the form leaves the chat and is not edited there again. Title and author stay as Open Library gave them. Page count and ISBN stay as Open Library gave them and are not shown for the member to type. Other, and a request for more, do not add a book to the shelf. Title and author on the card are the confirmed record, so the member can check that the summary matches that book. Each card ends with a source line: "Title and author from the Open Library record", linked to the Open Library work page in a new tab, then where the summary came from. A record without a work key has the same line with no link. The link is built only from an Open Library work key, such as `/works/OL27448W`. A web page is linked only as the "Found via" page described under the agent.

## One failure case

The form is filled in. The write fails becausxe the title or author is missing, or the meeting is not accepting nominations, shown as "The shelf is not accepting books right now." The member sees the error. The book is not added. The selection stays for another save, without a new search. Books already on the meeting stay unchanged.

## Three acceptance criteria

1. Given “a ship sinks, the author is erik larson” during a meeting that is accepting nominations, when the member selects *Dead Wake* and saves, then the shelf gains *Dead Wake* by Erik Larson with the summary that was on the form. Checked by `test_saving_dead_wake_adds_it_to_the_nomination_list` in `tests/test_routes.py`.
2. Given the Greg Bear example, when the reply is shown, then *Blood Music* by Greg Bear is offered only if Open Library returned it. If not, the reply asks for more and does not offer a different book that only has “bear” in the title. Books already on the meeting stay unchanged. Checked by `test_blood_music_is_offered_only_when_open_library_returns_it` and `test_a_miss_asks_for_more_and_offers_no_book` in `tests/test_routes.py`.
3. Given a selected book and a meeting that is not accepting nominations, when the member saves, then the write fails, the selection stays, the book is not added, and books already on the meeting stay unchanged. Checked by `test_a_closed_meeting_keeps_the_saved_list_and_reports_the_error` in `tests/test_routes.py`.

## Outside version one

Version one does not rebuild voting, accounts, or results. It is not a phone app. It does not write back to Open Library, scan a barcode, track reading, or run a discussion. It does not save a book the member did not select. A book Open Library does not return is not shown, even when web pages name it, because Open Library can miss newer or niche books. Showing such a book as unconfirmed, linked to the page that named it, is left for a later version. Find and suggest both let the model search Open Library and the web. The summary does not. The shelf in this finder is the list the member reopens after a restart. There are no accounts, so the shelf is one list that every visitor shares, and its wording says "the shelf," not "my shelf." The app is packaged with Docker and deployed on Cloud Run, with its database password, model token, and web search key in Secret Manager. The image sets `OPENAPI_URL` empty, so `/docs`, `/redoc`, and `/openapi.json` are hidden there. A commit message containing `[ci skip]` or `[skip ci]` skips the GitHub Actions workflows and the Cloud Build trigger.

Later: tie the shelf into the club's voting app, so a book on the shelf can be nominated for a meeting. The shelf is a stand-in until then: once the finder is tied into the voting app, the screen and buttons go back to saying nominations, which the database and API already use. Also look up a book the club already nominated, to nominate it again or only to read it, and look up the previous winning book. That reads the voting app. Names, emails, and vote counts stay out of the prompt. Also later: tabs for several searches at once. Also later: make sure a Found via link matches the live page. The web search returns its own saved copy of each page, and that copy can be out of date: a Reddit thread was linked for *The Demonologist* because a comment in the saved copy named it, but that comment is no longer on the live page. A later version should check the live page before linking it, or say on the card that the link comes from a saved copy.

## Summary source

A usable Open Library description has at least 40 characters, and at least four in five of its letters are basic Latin letters. A missing, tiny, or non-English description is not usable. The Open Library description is kept on the work either way.

When the description is usable, the summary call rewrites it in the model's own words. When it is not usable, the summary call may use what the model already knows. The member sees one summary. Under it, the card's source line says "Summary rewritten from the Open Library description." or "Summary written by AI, with no source to check it against." An empty summary has no summary label. When that call returns nothing, or marks the summary as giving away the ending, the summary stays empty until the member writes it. A failure in that call leaves the summary empty and still returns the card. There is no web search.

## Newest book

When the member asks for an author's newest or latest book, the model uses the same search tools. The cutoff note does not appear on the reply. Open Library does not replace the model's choice with a different record chosen only by year.

## Open questions

None for version one. The summary source and the newest-book lookup are decided above.
