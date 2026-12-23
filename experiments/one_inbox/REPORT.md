# One inbox: the report

**The problem.** One person runs seven or more *orchestrators* (sessions that start and follow other sessions). Each has
its own *board*, a page listing what it asks, what runs and what is on hold. To learn what needs an answer, the person
opens seven pages. Reading and deciding is what they have least time for.

**What was built.** `basstler orchestration inbox` reads the exported rows of all boards and writes one page:

- *Need you*: one question or review at a time, the most urgent first, with how long it waited, how long it takes and
  what waits behind it. The list of all of them is one press away.
- *Otherwise stuck*: work nobody moves, who has to act, and how much waits behind it.

A question two boards ask appears once and names both. One already answered is not asked again. A row that cannot be used
is named, on the page and in the terminal.

**The order.** Things that wait behind the answer, times (1 + days waited / 7), divided by the minutes the answer takes.

## Try it

    .venv/bin/basstler orchestration inbox test_support/basstler_testing/dataset/orchestrator-boards --today 2026-12-23

Then open `inbox.html`. For your own boards, export each to a folder: `<boards>/<board>/board.jsonl`, `items.jsonl`,
`map.jsonl`, `answers.jsonl` (`.json` works too), and give `<boards>`. The three mock-ups are in `mockups/`.

## Measured against the numbers committed first

At phone width, on a sample of seven boards made from this repository's public pull requests. Seven boards today: 592,
689, 378 and 888 words.

| Task | Limit | Pages opened | Presses | First version | Now | |
|---|---|---|---|---|---|---|
| Know what needs me | 296 words (50 %) | 1 | 1 | 206 | 223 (38 %) | met |
| Answer the three most urgent | 206 (30 %) | 1 | 3 | 206 | 207 | **missed by one word** |
| What is stuck, and why | 151 (40 %) | 1 | 1 | 135 | 117 (31 %) | met |
| All in one sitting | 444 (50 %) | 1 | 5 | 441 | 445 | **missed by one word** |

- A stricter limit for the first task, 207 words, is broken too. The numbers of the pull requests are read there now;
  the readers had asked for them. The page was not shortened to pass.
- What waits behind the review of #486 is **31 everywhere**. The mock-up *Standstill* showed 12.
- **Reading test of the first version**, two fresh readers: both found all 12 matters. One named the right three most
  urgent, the other two of them. What is stuck: 5 of 5 and 4 of 5. The wording that misled both is changed; the new
  version has not been read by a fresh reader.

## It passed on the sample and failed on real boards

The first version met every number above, and its *stuck* list was of no use on real boards. It listed far more rows than
need the person, for two reasons the sample hardly contains: steps that are merely later, and long stacks of pull
requests in which each waits for the one before. Now each wait is followed to its end, and only the ends nobody moves are
listed. The sample had tested the reading, not the variety of real boards, so a pass on it says little about them.
`test_support/basstler_testing/dataset/orchestrator-boards-stacked` holds invented rows of that shape.

## How far the order can be trusted

The rule assumes that 25 changed lines are reviewed in a minute.

- **With 10**: the same order for all twelve.
- **With 60**: the first three stay, so the hypothesis holds, but barely: third and fourth are 3.143 and 3.136. From 61
  lines a minute on, a review (#464) takes third place. Further down, short reviews move ahead of questions.
- **With today's rows**, which say neither when something was asked nor how long a review is: two of the first three stay
  (#235, and #315, which is #454 on another board). The hypothesis holds, at its limit. Two things go wrong: the review
  of #486, about 6 hours, comes second, because an unknown length counts as 15 minutes; and #454 and #315 are asked twice.
  The page says "length not known" and "at least 1 day ago", but the order is weaker.
- **When a board says neither a length nor what waits**, a place in the order means little. The page then says at the top
  how many matters could be ranked, and marks the others "not ranked".

## Fields the boards should gain

All optional, on an item: `asked` (the day it first waited), `lines` (changed lines of a pull request), `matter` (one name
for a question two boards share), `worked_on` (whether a session works on a hold), `minutes` (time to try something out).
`lines` matters most, then `matter`.

## What it does not do

- It cannot write answers back. They stay on the page until it is closed, and one press copies them, sorted by board.
- It follows a wait only where a map says what comes after what. "Waits for #12" in a note is not understood.
- It reads exported files, not live boards, so it is as old as the export.
- Its script is checked by hand and by `measure.js`, not in the test suite: this package has no browser for tests, and
  adding one is a new dependency.
- One sample, and part of its wording is invented. No real board was opened.

## Recommendation: split and land, after a run on real boards

First run this version on the real boards again, and give its text to a fresh reader. If it holds, these pull requests:

1. Read exported board rows, naming each one that cannot be used.
2. What waits for what across boards, and the same matter once.
3. The order, with its assumptions as settings.
4. The page and the command.
5. The five new fields in what orchestrators are told to write.
6. Later: write answers back to the boards. This saves the most, and needs a decision on who may write there.

Drop it if, on real boards, most rows end up as "not known" and the new fields are not wanted.
