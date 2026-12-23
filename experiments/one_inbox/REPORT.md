# One inbox: the report

**The problem.** One person runs seven or more *orchestrators* (sessions that start and follow other sessions). Each has
its own *board*, a page listing what it asks, what runs and what is on hold. To learn what needs an answer, the person
opens seven pages.

**What was built.** `basstler orchestration inbox` reads the exported rows of all boards and writes one page:

- *Need you*: one question or review at a time, the most urgent first, with how long it waited, how long it takes and
  what waits for it. The list of all is one press away.
- *Otherwise stuck*: work nobody moves, who has to act, and what waits behind it.

**The order.** Things that wait for the answer, times (1 + days waited / 7), divided by the minutes the answer takes.

## Try it

    .venv/bin/basstler orchestration inbox test_support/basstler_testing/dataset/orchestrator-boards --today 2026-12-23

Then open `inbox.html`. Other boards: one folder each, with `board.jsonl`, `items.jsonl`, `map.jsonl`, `answers.jsonl`.

## What it gains, and what not

**It does not save words.** An earlier version of this report said it needs 35 % of them. That compared titles in the
inbox with full texts on the boards. Like for like, on the sample:

| Words read to know what needs you | Seven boards | First version | Now |
|---|---|---|---|
| Titles only | 140 | 145 | 161 |
| Every text | 607 | 677 | 726 |

**The gain is elsewhere**: one page to open instead of seven, a question of two boards met once (when both give it one
name), what waits for an answer beside the question, and an order.

## Measured against the numbers committed first

At phone width, on seven sample boards made from this repository's public pull requests.

| Task | Limit in words | Pages | Presses | First version | Now | |
|---|---|---|---|---|---|---|
| Know what needs me | 296 | 1 | 1 | 206 | 223 | met |
| Answer the three most urgent | 206 | 1 | 3 | 206 | 215 | **missed** |
| What is stuck, and why | 151 | 1 | 1 | 135 | 117 | met |
| All in one sitting | 444 | 1 | 5 | 441 | 458 | **missed** |

Taken strictly, the hypothesis is refuted: each correction made the page truer and longer. Two fresh readers of the first
version found all 12 matters; one named the right three, the other two of them. No fresh reader has read the present one.

## A much simpler page

`mockups/simple.html`: one list of all open rows with title, board and link, what is on hold below, no order.

| Task | Simple page | Inbox |
|---|---|---|
| Know what needs me | **164 words**, 13 rows: one question twice | 223 words, 12 |
| Answer the three most urgent | cannot say which; for one who knows: 4 pages, 322 words | 1 page, 215 words |
| What is stuck, and why | 224 words without the why, 522 with it | **117 words** |

It is better for the first task and worse for the other two. Fresh readers decide: `reading_test/pages/simple.txt` beside
`inbox.txt`.

## It passed on the sample and failed elsewhere, twice

- **On real boards** the first *stuck* list was of no use: it named steps that are merely later, and long stacks of pull
  requests one by one. Now each wait is followed to its end, and only ends nobody moves are listed.
- **A second reader of the code** found seven faults. The worst: "Nothing needs you" although no row could be read, two
  pages taken for one, and one answer given to two boards that recommend different ones. All are fixed, each with a test
  that failed first, except "Not now", which got stuck and was checked in a browser by hand.

So a pass on the sample says little. The order also rests on an assumption, 25 changed lines a minute: from 61 on, the
third most urgent changes. Where boards give no lengths and no map, the page says how few matters could be ranked.

## What it does not do

- It cannot write answers back. They are copied by hand, sorted by board.
- It follows a wait only where a map gives it, not where a note says "waits for #12".
- It is as old as the exported files.
- Its script has no automatic test: this package has no browser for tests, and adding one is the maintainer's decision.

## Recommendation: split, and land the simple part first

1. Read exported rows, naming each that cannot be used.
2. The command, writing the **simple page**: useful at once, on any board.
3. What waits for what: the *stuck* list, and one question of two boards asked once.
4. New optional fields in what orchestrators write: `asked` (since when), `lines` (length of a review), `matter` (a name
   two boards give one question), `worked_on` (whether someone works on a hold), `minutes` (time to try something).
5. The order and the one-at-a-time view, **only if** boards then write these fields and fresh readers do better with it.
6. Later: write answers back to the boards.

Drop 5 if most matters on real boards stay "not ranked".
