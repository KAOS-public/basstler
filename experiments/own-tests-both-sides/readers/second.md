Your answer is stored. The directory now also holds `page.txt`: the text of a page that is
offered to reviewers beside this pull request. It was made by running the tests that the pull
request adds or edits on the code before it and on the code after it. Lines marked with "▸"
are folded on the page: a reviewer sees that line first and what is indented below it only
after opening it.

Read the page and compare it with your `answer.md`, the description and the diff. Then write
`verdict.json` in the same directory:

{
  "verdict": one of "tells something true and useful that I had not seen", "nothing new", "misleads",
  "claim": the one thing it told you, or the one thing it would make a reviewer believe that is false; "" for "nothing new",
  "quote": the words of the page that say it, copied,
  "why": one or two sentences
}

Be strict in both directions. "Had not seen" means that it is not in your `answer.md` and that
you had not understood it from the diff; a page that shows with values what you had already
written is "nothing new". "Useful" means that a reviewer would look at something, decide
something or trust something differently because of it. "Misleads" means that a reviewer who
believes the page would believe something false about the change. If both a useful and a
misleading thing are there, the answer is "misleads". Then you are finished: reply only: done.
