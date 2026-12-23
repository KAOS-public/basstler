# One inbox: the report

**The problem.** One person runs seven or more *orchestrators* (sessions that start and follow other sessions). Each has
its own *board*, a page listing what it asks, what runs and what is on hold. To learn what needs an answer, the person
opens seven pages. Reading and deciding is what they have least time for.

**What was built.** `basstler orchestration inbox` reads the exported rows of all boards and writes one page:

- *Need you*: one question or review at a time, the most urgent first, with how long it waited, how long it takes and
  what waits behind it. The list of all of them is one press away.
- *Otherwise stuck*: work that waits for something else than the person, and who has to act.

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

| Task | Target | Pages opened | Presses | Words | |
|---|---|---|---|---|---|
| Know what needs me | 50 % | 1 | 1 | 206 (35 %) | met |
| Answer the three most urgent | 30 % | 1 | 3 | 206 (30 %) | met, with nothing to spare |
| What is stuck, and why | 40 % | 1 | 1 | 135 (36 %) | met |
| All in one sitting | 50 % | 1 | 5 | 441 (50 %) | met, by 3 words |

- The first version missed two of these limits, by 3 words and by 1. One line was then shortened.
- The target for *stuck* was 30 % at first. It could not be reached, because the rows' own texts are longer.
- What waits behind the review of #486 is now **31 everywhere**. The mock-up *Standstill* showed 12.
- **Not done: the reading test of this page.** A fresh reader has to answer `reading_test/QUESTIONS.md` from
  `reading_test/pages/inbox.txt`. The part of the hypothesis about missed or wrong answers is open until then.

## How far the order can be trusted

The rule assumes that 25 changed lines are reviewed in a minute.

- **With 10**: the same order for all twelve.
- **With 60**: the first three stay, so the hypothesis holds, but barely: third and fourth are 3.143 and 3.136. From 61
  lines a minute on, a review (#464) takes third place. Further down, short reviews move ahead of questions.
- **With today's rows**, which say neither when something was asked nor how long a review is: two of the first three stay
  (#235, and #315, which is #454 on another board). The hypothesis holds, at its limit. Two things go wrong: the review
  of #486, about 6 hours, comes second, because an unknown length counts as 15 minutes; and #454 and #315 are asked twice.
  The page says "length not known" and "at least 1 day ago", but the order is weaker.

## Fields the boards should gain

All optional, on an item: `asked` (the day it first waited), `lines` (changed lines of a pull request), `matter` (one name
for a question two boards share), `worked_on` (whether a session works on a hold), `minutes` (time to try something out).
`lines` matters most, then `matter`.

## What it does not do

- It cannot write answers back. They stay on the page until it is closed, and one press copies them, sorted by board.
- It reads exported files, not live boards, so it is as old as the export.
- Its script is checked by hand and by `measure.js`, not in the test suite: this package has no browser for tests, and
  adding one is a new dependency.
- One sample, and part of its wording is invented. No real board was opened.

## Recommendation: split and land, after a run on real boards

First run it on the real boards, and give the page's text to a fresh reader. If it holds, these pull requests:

1. Read exported board rows, naming each one that cannot be used.
2. What waits for what across boards, and the same matter once.
3. The order, with its assumptions as settings.
4. The page and the command.
5. The five new fields in what orchestrators are told to write.
6. Later: write answers back to the boards. This saves the most, and needs a decision on who may write there.

Drop it if, on real boards, most rows end up as "not known" and the new fields are not wanted.
