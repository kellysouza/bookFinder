# ICS 603 Final Project Proposal

## Project goal

A book finder that helps a book club member nominate a book they have in mind, or a book of a type they like.

## Intended user and problem

The user is a member of my book club nominating a book for the next meeting. I already run the club’s web app. Add a Book fills the nomination form from Open Library only when the title or author is close to what the member types. A partial title, a misspelled author, or a description of the book does not find it. The form cannot suggest a type of book. When a record is found, its description is often missing, in another language, or wrong, so a voter cannot tell the books apart.

Find means the member has one book in mind. They can use the finder to fill the form even when they already know the title and author. Suggest means they have no particular book, only a type. The member chooses which before typing: **I have one in mind** (find) or **I need help coming up with one** (suggest). Today’s search covers only find, and only when the title or author is already close.

## Example input

> author’s name was greg something, the title had bear in it, and it was biology science fiction

The book is *Blood Music* by Greg Bear. “Bear” is the author’s last name, not a word in the title. A title search for “bear” does not return it. The finder should search the author.

## Sample input set

Rows 1–3 and 6 are realistic examples I can share. Rows 4, 5, 7, and 8 are synthetic. Rows 4 and 8 were checked against Open Library on October 16, 2026. No input names a person.

On find, a title-like word or phrase inside the member's latest line is searched in Open Library. The whole line does not have to be a title, and the line does not have to be short. A catalog title that is the same as that word or phrase, one letter off, or a longer subtitle is shown, ignoring a leading "The" or "A". Up to three are shown. A different book that only contains the word, such as a sneak peek, is not. A line with no title-like word, and a line whose words are not close to a catalog title, falls through to the web search. On suggest, the model writes a short search for books or novels, the web search returns pages, and the model names only books those pages support. Open Library still confirms each name from the web. The page shows at most three Open Library records, each with title, author, and a jacket summary. The summary does not give the ending, the twist, or the culprit. It does not talk about itself or say that plot details are missing. A death that is the premise, such as the death of a planet, may stay. When the summary gives the ending away, the card stays and that summary is left empty for the member. The request does not fail. The reply counts only the cards on the page.

1. Realistic. Find. The example above. Expect *Blood Music*, Greg Bear, when the web results name it and Open Library returns it. If it does not, ask for more. Do not offer a different book that only has “bear” in the title.
2. Realistic. Suggest. “a book with themes like Brave New World.” Expect books about a controlled society, such as *1984* or *Fahrenheit 451*, when the web results support them and Open Library returns them. If none fit, ask for more.
3. Realistic. Suggest. “a sci-fi book by Aldous Huxley.” Expect *Brave New World* when the web results support it and Open Library returns it.
4. Synthetic, checked. Find. “a ship sinks, the author is erik larson.” Expect *Dead Wake*, Erik Larson, when the web results name it and Open Library returns it. Those words as typed return nothing from Open Library. A title-and-author search does.
5. Synthetic. Summary. Same input as row 8. If that record’s description is missing, not in English, or unusable, expect an editable English summary. It may say a murder happens on a train. It does not name the culprit. A usable description is still rewritten, not copied.
6. Realistic. Suggest. “a book about space travel with mystery and aliens.” Expect books the web results support and Open Library returns, or a request for more about the kind of book. That request does not ask for a title.
7. Synthetic. Find. “the martian.” Expect *The Martian*, Andy Weir, when the web results name it and Open Library returns it. This is the case where the member already knows the book and uses the finder to fill the form.
8. Synthetic, checked. Find. “agatha something, murder on a train.” Expect *Murder on the Orient Express*, Agatha Christie, when the web results name it and Open Library returns it.

## Expected result and value

The member sees up to three books, selects one, and gets title, author, and summary on the nomination form. While the search runs, the page says what it is doing, in plain words: thinking about the question, searching for the phrase it wrote, then how many options it found while it looks up the details. It does not name the web search, the catalog, or the model. They can edit the summary. Page count comes from Open Library when it has one, and the form does not ask for it. Save adds the book to the list the club votes on.

The check against today’s work: the Greg Bear scrap that Add a Book misses ends as *Blood Music* on that list, and a voter can use the summary without rewriting it.

## Big-picture sketch

The paper photos are not numbered. These are the screen areas. `?` marks an open question.

1. A chat. The member chooses find or suggest, then sends clues one line at a time. The conversation and the message box stay together. The book cards come next, and the nomination form comes after the cards. The model replies to each line and keeps up to three likely books, updating them as clues arrive.
2. Up to three books selection returned to the user, or a request for more input. Each shows title, author, and  brief summary.
3. The member selects one book, or chooses Other, supplies more info and returns to the chat.
4. The agent writes the summary and presents it to the user for approval or iteration.
5. The member edits or accepts the summary. Title and author come from Open Library and are shown on the form. Page count is stored from Open Library when present and is not a field the member fills. The model does not invent it. `?` Where the plot comes from when Open Library’s description is unusable.
6. Agent writes the selected book info and agreed upon summary to the nomination form. Choosing Use this book scrolls that form into view.
7. User clicks save, then the book is on the nomination list. That list is its own screen, linked from the chat. It is not shown beside the conversation.

![Areas 1–2: one box, then up to three books or a request for more](sketches/02-finder-screen.jpg)

![Areas 3–4: select a book or Other, then edit or accept the summary](sketches/03-after-suggestion.jpg)

![Area 5: the nomination form, then save](sketches/04-accept-and-save.jpg)

The next photo is a note of the goal, not a screen: find one book, or suggest one. The member chooses which before typing. The last photo is the existing nomination form. Today the member fills it by hand. Version one fills it from the finder. 

![Goal: find one book, or suggest a book by author or content](sketches/01-book-finder-goals.jpg)

![Today the form is filled by hand. Version one fills that same form.](sketches/05-current-vs-new.jpg)

## Workflow or component sketch

![Path from typed input to the nomination list](sketches/06-workflow.png)

## Data source and access

There are two data sources. 

The first is Open Library, a public API with no key required. The finder searches it by the title and author of each book the model names, or with the member's words or the author's name when the model names none. Fields used: title, author, description, page count when present, and ISBN. Subjects may be read while a summary is written and are not stored.

On find, a title-like word or phrase inside the member's latest line is searched in Open Library. The whole line does not have to be a title. The web search runs when the line has no title-like word, or when those words are not close to a catalog title, and it runs on suggest. It is Tavily's basic search, one call, using `TAVILY_API_KEY` from the environment. The model writes the short search phrase from every member line in that chat, not only the latest one. The member does not see it. The phrase keeps what the member asked for, clarifies vague wording, and makes clear the results should be books or novels. Pages from that search are not shown. The model may name only a book whose title appears in those pages. Open Library then confirms the name. The summary does not use this search. An author's newest book does: it is the same search, and Open Library confirms the title those pages support.

There is also a local database for this finder. It is Neon Postgres. The application reads its connection string from `DATABASE_URL` in the environment. Cloud Run connects as `bookfinder_app`. That login can read and insert, and it can update a session when the member adds a line. It cannot update any other table, and it cannot delete. Voting, accounts, and the club's older nominations stay in the voting app. This database is the search part only. 

Neither source is sensitive. 

## Up to three core features

1. An agent chat. On find, a catalog title close to a title-like word or phrase in the line comes from Open Library and the web search is skipped. Otherwise, and on suggest, a web search supplies the pages, the model names books those pages support, and Open Library checks them. Find returns one book when the pages clearly support one, and up to three when several are equally likely. A close title search also returns up to three. Suggest returns up to three. The page shows at most three. Otherwise the reply asks for more information.
2. Book summary generation. 
3. The member selects a book, edits the description, and saves it onto the nomination list the vote already reads. Title, author, page count, and ISBN come from Open Library. The form shows title and author. Page count and ISBN are saved with the book and are not fields the member fills. The nominations list shows the page count with the summary when Open Library had one.

## LLM role

On find, a title-like word or phrase inside the member's latest line is searched in Open Library. The whole line does not have to be a title, and the line does not have to be short. A catalog title that is the same as that word or phrase, one letter off, or a longer subtitle is shown, ignoring a leading "The" or "A". Up to three are shown. A different book that only contains the word, such as a sneak peek, is not. Books already on the page are left out. When the line has no title-like word, or those words are not close to a catalog title, find continues with the web search. On suggest, the model is the brain, not the source of the book. The first call writes one short search phrase from every member line in the session, the current one and the earlier ones, oldest first. On suggest it searches for books of that kind. When find reaches this search, the naming call returns one book when the pages clearly support one, and up to three when several are equally likely. On suggest it returns up to three. There is no separate certainty score. Certainty is how many titles that call keeps. A follow-up such as "lighter, more YA" is folded into the phrase with the first request. The books already on the page are listed with that phrase, and the next search looks for other books. Those books are left out of the next cards. The member sees that phrase in the status line, as in "Searching for YA space romance." The member does not see the links or the snippets. Tavily runs that phrase and returns pages. The next call may name only a title that appears on those pages. A book whose title is absent is dropped before Open Library is asked. Open Library is asked in that order and is the source of the title, author, year, description, page count, and ISBN that the card uses. Confirmation stops at three records. A follow-up message clears the cards already on the page, including when the new search fails or returns nothing. A reply that states a count states the number of cards. Otherwise, when at least one card is kept, the reply is "Here are some you could nominate." No endings, twists, culprits, or deaths. A reason that says the book does not fit is not shown as a card.

Second call. It checks the named books in Open Library by title and author before they are shown. A catalog title that is that name without a leading "The" or "A" is the same book. When the titled search returns a different record, the search is asked again without that word. It does not fill the form from memory.

Third call, once per kept book. Input: title, author, the typed text, and the Open Library description. Output: the summary in the model’s own words, not a copy or a translation of Open Library. The summary is written to at most 500 characters and ends on a complete sentence. A longer one is sent back to be written again. It is not cut off after it is written. If the rewrite is still longer, that summary is shown. A sentence that talks about the summary, says the plot is missing or not included, or says the writer does not know the story, is left out. Page count is not an output of this call. When the Open Library description is usable, this call rewrites it. When it is not, the call may use what the model already knows. The card shows that one summary. It does not name Open Library, and it does not show the catalog description beside the summary. An empty summary stays empty until the member writes it. An idea is not stored as a book until Open Library confirms it.

## Data use

Look up Open Library by the title and author of the books the model names, or with the member's words or the author's name. Compare those records with the typed text and with titles this finder already saved. Do not look up votes, accounts, or the voting database.

## Saved records

This finder’s database keeps the search, not the vote. An idea the model names is not a book until Open Library confirms it. Books Open Library returns but the page never shows are not stored. Subjects are not stored.

- **Session:** one search conversation. It stores the member’s request. It has the searches run in that conversation and the books that were offered.
- **Search:** one lookup. On find, a close title stores the member's words as the Open Library search. Otherwise, and on suggest, the first row is the web phrase, and later rows are Open Library lookups by title and author. Each row stores the words sent and how the call ended: books came back, nothing matched, or the call was rate-limiting or down. It belongs to one session. The trace records each catalog query and how many records it kept, and the web search phrase the model wrote. The stored search row does not.
- **Work:** one book. It stores the Open Library title, page count when present, ISBN, and the Open Library description. The same book found again is the same work.
- **Author:** one person, one row for one Open Library spelling. Greg Bear on two books is one author. An author stays even if every book of theirs is deleted.
- **Authorship:** one author of one book. A book has one of these for each author. An author has one for each book. Deleting the book or the author deletes that connection. The other books and the author stay.
- **Offering:** one session showed one book, and the member picked it or rejected it. It always belongs to a session and a book. Deleting either one deletes the offering. Deleting a session does not delete the book.
- **Nomination:** created only on save. It points at one book, and at the session when that session still exists. It stores the description the member wrote and whether the post to the voting app succeeded. It does not copy the title, author, page count, or ISBN. Another nomination of the same book has its own description. Deleting the book deletes the nomination. Deleting the session leaves the nomination and clears the session, so the nomination still says which book was nominated.

The voting app’s nomination gains a page-count field. That row is written only by the existing add-book save, and only while the meeting is accepting nominations. Other creates no nomination. A failed post stays on this finder’s nomination.

## Searchable text

The description the member saved, the Open Library description, and what the member typed. Those embeddings are written when the member saves, after the cards are shown. A search for a kind of book is a search by meaning over those descriptions, stored as embeddings with pgvector in this same database. It is not a match on an Open Library subject. On the nominations screen the member searches the saved nominations. The box is labeled Search nominations. It is not in the chat. A passage is stored once for one embedding model, with a hash of the model name, the text, and the place it came from. The search shows the matching nomination: its title, its page count when Open Library had one, and the description the member saved. A cosine similarity below 0.35 means nothing matched. That cutoff sits between a controlled-society description and an unrelated line, measured with the project's fake embedder. The same cutoff is used for the gateway embeddings until it is measured again on those vectors.

## Human review

Save is the confirmation. Until then the member can edit the description. After it is saved, the form leaves the chat and is not edited there again. Title and author stay as Open Library gave them. Page count and ISBN stay as Open Library gave them and are not shown for the member to type. Other, and a request for more, do not write a nomination. Title and author on the card are the confirmed record, so the member can check that the summary matches that book. The card does not mention Open Library.

## One failure case

The form is filled in. The write fails becausxe the title or author is missing, or the meeting is not accepting nominations. The member sees the error. The book is not added. The selection stays for another save, without a new search. Books already on the meeting stay unchanged.

## Three acceptance criteria

1. Given “a ship sinks, the author is erik larson” during a meeting that is accepting nominations, when the member selects *Dead Wake* and saves, then the vote list gains *Dead Wake* by Erik Larson with the summary that was on the form. Checked by `test_saving_dead_wake_adds_it_to_the_nomination_list` in `tests/test_routes.py`.
2. Given the Greg Bear example, when the reply is shown, then *Blood Music* by Greg Bear is offered only if Open Library returned it. If not, the reply asks for more and does not offer a different book that only has “bear” in the title. Books already on the meeting stay unchanged. Checked by `test_blood_music_is_offered_only_when_open_library_returns_it` and `test_a_miss_asks_for_more_and_offers_no_book` in `tests/test_routes.py`.
3. Given a selected book and a meeting that is not accepting nominations, when the member saves, then the write fails, the selection stays, the book is not added, and books already on the meeting stay unchanged. Checked by `test_a_closed_meeting_keeps_the_saved_list_and_reports_the_error` in `tests/test_routes.py`.

## Outside version one

Version one does not rebuild voting, accounts, or results. It is not a phone app. It does not write back to Open Library, scan a barcode, track reading, or run a discussion. It does not save a book the member did not select. Find searches Open Library when the member's line contains a title-like word or phrase that is close to a catalog title. Suggest searches the web, and so does a find with no title-like word. The summary does not. The nomination list in this finder is the list the member reopens after a restart. The app is packaged with Docker and deployed on Cloud Run, with its database password, model token, and web search key in Secret Manager. The image sets `OPENAPI_URL` empty, so `/docs`, `/redoc`, and `/openapi.json` are hidden there. A commit message containing `[ci skip]` or `[skip ci]` skips the GitHub Actions workflows and the Cloud Build trigger.

Later: look up a book the club already nominated, to nominate it again or only to read it, and look up the previous winning book. That reads the voting app. Names, emails, and vote counts stay out of the prompt. Also later: tabs for several searches at once.

## Summary source

A usable Open Library description has at least 40 characters, and at least four in five of its letters are basic Latin letters. A missing, tiny, or non-English description is not usable. The Open Library description is kept on the work either way.

When the description is usable, the summary call rewrites it in the model's own words. When it is not usable, the summary call may use what the model already knows. The member sees one summary. The page does not say where it came from. When that call returns nothing, or marks the summary as giving away the ending, the summary stays empty until the member writes it. A failure in that call leaves the summary empty and still returns the card. There is no web search.

## Newest book

When the member asks for an author's newest or latest book, that request is a web search for the book. Open Library confirms the title the pages support. The cutoff note does not appear on the reply. Open Library does not replace that title with a different record chosen only by year.

## Open questions

None for version one. The summary source and the newest-book lookup are decided above.
