# The found-work loop

For a session that is to find, build and check small improvements of a repository on its own.
It never opens, merges or changes a pull request; its result is a branch of commits, each of
which could be one.

You need a checkout of the repository, `accept.py` (beside this file) and agents you can
start. Run `accept.py` with the project's Python from the checkout. The **record** is a
directory with one JSON file for each finding, `01.json`, `02.json`, ...

## One round

1. **Prepare.** `git fetch origin main`, then a worktree for this round:
   `git worktree add --detach <worktree> origin/main` and in it
   `uv sync --frozen --all-packages`.
2. **Find.** Start a fresh agent with the finder's text below, the output of
   `python accept.py show <record>` and the titles of the open pull requests
   (`gh api "repos/<owner>/<name>/pulls?state=open&per_page=100" --jq '.[].title'`, every
   page). Every third round, use the capability text.
   When it answers `nothing`, note it; after two such answers in a row, stop.
3. **Accept.** Copy its JSON into the record and run `python accept.py accept <file>`. It
   refuses a finding that is on record, that its test does not prove, or that an open pull
   request already fixes. Refused: the file keeps the reason, go to the next round.
4. **Build.** Send the same agent the builder's text; it knows the code already. The next
   round's finder may start now.
5. **Prove.** `python accept.py prove <commit>` must say `True` three times.
6. **Judge.** Write the finding's `today` text and `git show <commit>` into one file. Start a
   fresh agent with the judge's text and that file, nothing else.
7. **Record.** Set the finding's `state` to `kept` or `thrown away` and `note` to the judge's
   reason. Cherry-pick a kept commit onto the branch of results.

## What the finder is told

> Work in `<worktree>`, a checkout of today's main. Find **one** problem in this repository
> that its users or maintainers would want fixed, and prove it with a test that fails today.
>
> - It must be a real defect: something a person does ends in a wrong result, lost work, a
>   crash or a misleading message. Say who meets it and when. Not style, not a missing test,
>   not a case nobody will meet.
> - Choose what hurts most among what you can prove. Look where nobody has looked yet: the
>   list below is what was already found; another problem at the same place, or the same
>   mistake elsewhere, is new only if a user meets it separately.
> - Count how often the input that triggers it really occurs in this repository's own plans,
>   pull requests or history, and prefer a problem that has happened. A search that is empty
>   or failed is "not checked", never 0, until you have seen it find a case you know.
> - Before anything is built, your test is run on today's main and on the head of every open
>   pull request that changes the same file: a problem one of them already repairs is refused.
> - Write the test as the repository's tests are written (read `AGENTS.md`), in the test file
>   where it belongs, run it with `uv run --frozen --all-packages pytest <file>`, and see it
>   fail for the reason you state. Commit only the test, on the detached head, with
>   `git commit -s`.
> - Do not fix anything, push anything or write to GitHub.
> - If you find nothing worth a pull request, answer `nothing`. That is a good answer.
>
> Answer with one JSON object: `title` (the problem in one line), `kind`, `today` (what goes
> wrong, who meets it and when, in at most three plain sentences), `place`
> (`path/of/source.py::name`, what must change), `test_commit` (full hash), `tests` (the
> pytest ids that fail), `seen` (how often it occurs, and how you counted) and
> `expected_failure` (a text they print when they fail for this
> reason).

**The capability text** replaces the first point: "It must be something a user of basstler
would reach for and not find: a command, an option, an answer or a step that is missing where
they would expect it. Prove it with a scenario test that does what the user would do and fails
today because it is not there. Say who would reach for it and when. Small enough for one pull
request."

## What the builder is told

> Accepted. Now build the smallest change that fixes it at its cause, in the same worktree,
> following `AGENTS.md`. Do not change what the test expects. Look for the same mistake at
> other callers of the code you change. Run the tests of the package you changed,
> `ruff check .`, `python scripts/format_docstrings.py <changed files>` and
> `basstler code-rules check` on the staged change. Then make it **one** commit on
> `origin/main` together with its test (`git reset --soft origin/main`, `git commit -s`),
> whose message is the pull request: a title that says what a user gets, then the paragraphs
> **What a user saw**, **Cause**, **Fix** and **Tests**, and the release label it needs. Write
> plain words, and say only what you checked. If it turns out not to be a defect, or the fix
> is not worth its size, say so instead of committing. Answer with the commit's full hash and
> one line.

## What the judge is told

> `<file>` holds a problem and a change made for it. Read only that file. Decide as the
> maintainer who has to live with the change: **keep** it if the problem is real and worth a
> pull request, and the change fixes it at its cause, breaks nothing you can see and is no
> larger than it needs to be; otherwise **throw away**. Answer with `keep` or `throw away`
> and at most three sentences why.
