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

**It does not save words**, as an earlier version of this report said. Like for like, on the sample, it takes more: 169
against 140 for the titles, 734 against 607 for every text.

**The gain is elsewhere**: one page to open instead of seven, a question of two boards met once (when both give it one
name), what waits for an answer beside the question, and an order.

## Measured against the numbers committed first

At phone width, on seven sample boards made from this repository's public pull requests.

| Task | Limit in words | Pages | Presses | First version | Now | |
|---|---|---|---|---|---|---|
| Know what needs me | 296 | 1 | 1 | 206 | 228 | met |
| Answer the three most urgent | 206 | 1 | 3 | 206 | 221 | **missed** |
| What is stuck, and why | 151 | 1 | 1 | 135 | 128 | met |
| All in one sitting | 444 | 1 | 5 | 441 | 478 | **missed** |

Taken strictly, the hypothesis is refuted: each correction made the page truer and longer.

## Against a much simpler page

`mockups/simple.html` is one list of all open rows with title, board and link, what is on hold below, no order. The rule
committed before the test: if fresh readers do as well with it, it is the one to recommend. They did not.

| Two fresh readers (models) for each page | Inbox | Simple page, with notes |
|---|---|---|
| Matters found | 12 and 12 of 12 | all; one reader counted one question twice |
| The three most urgent | right, right | 1 of 3, 2 of 3 |
| What stands still, and why | 5 and 5 of 5 | 5 and 5 of 5 |
| Words read to know what needs you | 228 | 394 (164 without the notes) |

Both readers of the simple page put a review of several hours first.

**The lesson is about facts, not layout.** The simple page lacked how long something waited, how long it takes and what
waits behind it. **The limits**: four readers, sample data, and a question that states the rule the inbox ranks by. So
the test shows that the facts can be found, not that the rule is the right one.

## It passed on the sample and failed elsewhere, three times

- **On real boards** the first *stuck* list was of no use: it named steps that are merely later, and long stacks of pull
  requests one by one. Now each wait is followed to its end, and only ends nobody moves are listed.
- **A second reader of the code** found seven faults. The worst: "Nothing needs you" although no row could be read, two
  pages taken for one, and one answer given to two boards that recommend different ones. All are fixed.
- **On real boards again**, every answer was taken for empty, so answered questions were asked anew. The sample's answers
  had a shape I had invented; real ones hold the key of an option and a note. Only the real boards showed it. Rows of a
  kind the page did not know were dropped, too; now they are listed under "Not understood, open the board".
  And work on hold that a map gives to the person was listed as stuck for another reason; now it is asked.

So a pass on the sample says little. The order also rests on an assumption, 25 changed lines a minute: from 61 on, the
third most urgent changes.

**Real boards write hardly any of the facts the order needs.** So the page now asks GitHub for the size of a pull request,
and counts a wait from the row's last change ("waiting at least since"). What stays unknown it calls so, and at the top
it says for how many matters the order rests on known facts. The rest is close to an unordered list.

## What it does not do

- It cannot write answers back. They are copied by hand, sorted by board.
- It cannot see that a pull request was merged meanwhile, if its row still asks for a review.
- With dozens of open matters the list of all is long and not sorted by board.
- It follows a wait only where a map gives it, not where a note says "waits for #12".
- It is as old as the exported files.
- Its script has no automatic test: this package has no browser for tests, and adding one is the maintainer's decision.

## Recommendation: keep the ranked page, and land the facts with it

1. Read exported rows, naming each that cannot be used.
2. New optional fields in what orchestrators write: `asked` (since when), `lines` (size of a review), `matter` (a name
   two boards give one question), `worked_on` (whether someone works on a hold), `minutes` (time to try something), and a
   map where one thing waits for another. **Without them the order means little.**
3. What waits for what: the *stuck* list, and one question of two boards asked once.
4. The command and its page. It makes `basstler-orchestration` require `basstler-github`, for the sizes.
5. Later: write answers back to the boards.

After two weeks of real use, look at the line that counts known facts. If most matters still lack them, drop the order
and show the list.
