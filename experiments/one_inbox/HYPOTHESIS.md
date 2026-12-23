# One inbox: hypothesis

Written on 2026-12-23, before any design. Never edited afterwards; notes are added at the end, with their date.

## The problem

One person runs seven or more orchestrators: sessions that start other sessions and check their work. Each has a board
of its own, a web page with the tabs Needs you, Plan map, Goals, Insights, Progress, Decisions and Log (issue #452
describes it). The person

1. has to open every board to find what needs them,
2. meets the same matter on two boards,
3. answers a question without seeing what the answer holds up,
4. cannot see at a glance whether anything stands still, or who has to move it.

Building is cheap. The person's reading and deciding is what everything else waits for.

## Three ideas, each for a different problem

| Idea | The problem it is for | Hypothesis | What would refute it |
|---|---|---|---|
| **Next question**: one question at a time, the one whose answer is worth most, with everything needed to answer it | The person has ten minutes and does not know which ten to spend | The three most urgent are answered with at most 30 % of the words the seven boards need | It needs more than 30 %, or a reader picks other questions than the stated order does |
| **Standstill**: a picture of all runs, where work queues and who can move it | Nobody can see what is stuck, least of all what nobody is looking at | What is stuck, and why, is known with at most 30 % of the words the boards need, and one page opened | It needs more than 30 %, or a reader misses something stuck or blames the wrong cause |
| **Morning letter**: two minutes of reading: what changed, what was decided for the person and can still be undone, what only they can decide | The person comes back after a night and has lost the thread | Everything that needs the person is known from at most 500 words, without a press | It takes more than 500 words or a press, or a reader misses something that needs them |

## The scenario

It is Wednesday 2026-12-23, 08:00 UTC. The person last looked on Tuesday at 18:00 UTC. Seven orchestrators hold 25 open
rows. Some need the person, and two matters are on two boards each. Some stand still for another reason. Some are
moving. The rows are made from basstler's public pull requests and issues; run names and the wording of questions are
invented where the public record has none. All four pages (the seven boards and the three ideas) show the same rows
with the same texts for title, reason and options. A page may leave a text out, never reword it in its favour, except
for the letter's connecting sentences, which are counted like any other word.

The three tasks:

1. **Know** everything that needs the person: each matter once.
2. **Answer** the three most urgent. For a pull request, the answer is the press that opens it for review; reading the
   pull request itself is the same on every page and is not counted.
3. **Say what stands still and why**: every row that is not moving and is not itself a question to the person, with who
   or what has to act.

**Most urgent** is decided by a rule, fixed here so that no page can choose its own:

    urgency = things held x (1 + days waited / 7) / minutes to answer

- *things held*: what cannot go on before the answer, the asked pull request itself included, so never below 1;
- *days waited*: since the question was first asked, on any board;
- *minutes to answer*: for a pull request its changed lines at 25 a minute; for a question the words of the question
  and its options at 200 a minute, plus the time to try something out where the question asks for that; at least 1.

Taking the largest of weight divided by time first gives the least total waiting (Smith's rule for one worker). The
waiting factor keeps an old small matter from being passed over for ever. The 25 lines a minute is an assumption.

## The measures

Counted by a script in a real browser at 390 px, from the visible text, for a reader who reads each view they open once,
from the top to the last thing the task needs, and never the same line twice:

- **opened**: pages opened;
- **pressed**: every press on a tab, a button or a fold;
- **words**: visible words read;
- **minutes**, calculated and not observed: words at 230 a minute, 2 seconds a press, 8 seconds a page opened.

Each task is measured from a cold start, then all three in one sitting.

**The reading test**: a fresh reader (a model that has seen neither this file nor the reasoning) gets one page's visible
text and does the three tasks. Recorded: right answers, missed ones, wrong ones. It shows whether the text can be
understood; it does not show whether a person finds the page calm.

## The numbers that count as success

A page is better than the seven boards on a task when it meets every number in the task's row.

| Task | opened | pressed | words, against the boards | reading test |
|---|---|---|---|---|
| 1. Know | 1 | at most 2 | at most 50 % | nothing missed, at most 1 wrong |
| 2. Answer three | 1 | at most 6 | at most 30 % | the right three |
| 3. Stuck and why | 1 | at most 2 | at most 30 % | at most 1 missed or wrong |
| All in one sitting | 1 | at most 10 | at most 50 % | - |

A page also has to work at 390 px and at 1440 px, in light and in dark, with nothing to scroll sideways.

## What decides the build

- One page meets all four rows: build it.
- No page meets all four, but two together do: build a union, and measure the union again. If the union misses a number
  that one of its parts met, it is worse than that part and the report says so.
- No page meets task 1 or task 3 at all: the hypothesis that one inbox saves reading is **refuted**. Then the boards'
  own texts are the problem, not their number.
- The boards do as well in the reading test, and a page saves less than half the calculated minutes: not worth
  building; drop it.

## What this cannot show

The rows are a sample from one repository, the minutes are calculated, and the readers are models. Whether the person
decides faster, or better, shows only in use.

## Notes added later

**2026-12-23, after the mock-ups were measured.** Nothing above was changed.

- *A counting mistake, corrected against the new pages.* The first count took the tab names again on each of the seven
  boards, although the rule above says never the same line twice. Corrected, the boards need 592 words for task 1
  instead of 692, and every new page looks worse for it.
- *The word target of task 3 could not be met.* The six rows that stand still have 119 words of title and reason; 30 %
  of the boards' 378 words is 113. The target was set without knowing that, and it stays as committed: missed.
- *"No page meets task 1 or task 3 at all" can be read two ways.* Task 1 is met by one page, task 3 by none. The report
  gives both facts and lets neither reading hide the other.
- *A reader who skims only the titles* on the seven boards needs 140 words for task 1, fewer than any new page read in
  full. What remains then are the seven pages to open and the two matters met twice.

## The union, 2026-12-23, before it was built

**What is built.** `basstler orchestration inbox` reads the rows of several boards from files and writes one page. The
page has two views, one press apart: *needs you*, one question at a time with the list of all of them behind a fold
(from Next question), and *stuck for another reason* (from Standstill). The morning letter is dropped: it met no task.

**Why a union, although the rule above does not ask for one.** No two pages together met all four rows, so the committed
rule gives no answer. The union is a judgement, and these numbers can refute it. The boards' counts stay the yardstick:
592, 689, 378 and 888 words.

| Task | opened | pressed | words, against the boards | reading test |
|---|---|---|---|---|
| 1. Know | 1 | at most 2 | at most 50 % | nothing missed, at most 1 wrong |
| 2. Answer three | 1 | at most 6 | at most 30 %, as before; Next question missed it with 34 % | the right three |
| 3. Stuck and why | 1 | at most 2 | at most 40 %, that is 151 words | at most 1 missed or wrong, against the corrected key |
| All in one sitting | 1 | at most 10 | at most 50 % | - |

*The corrected target of task 3.* 30 % was below what the rows' own texts take (119 words with #299, 104 without), so it
could not be met. 40 % leaves about 47 words for everything around them. It is easier than the first target, and
Standstill, with 44 %, would still miss it.

**What would refute the union**: a missed number in the table; more words than its own parts needed (207 for task 1, 167
for task 3); or a reader who gives different counts for what waits behind #486.

**Two more hypotheses, about the order.**

- *The assumed reading speed hardly matters.* With 10 or 60 changed lines a minute instead of 25, the first three stay
  the same. Refuted when one of them changes.
- *The order survives today's rows.* Today's rows say neither when something was asked nor how long a review is. Made
  from them alone, the first three still hold at least two of the same matters. Refuted when fewer do.

**Note of 2026-12-23, after it was built.** The first page that worked read 210 words for task 1 and 445 for all in one
sitting, so it broke the limit of 207 and missed 444 by one. One line under the card repeated the chosen minutes; it was
shortened, and the page now reads 206 and 441. Nothing else was changed after measuring. The results are in REPORT.md.

**Note of 2026-12-23, after two readers and a run on real boards.** Five things were changed after the measures above:

1. *Stuck* lists only where a wait ends and nobody moves it. What waits behind it is a count that unfolds. A wait that
   ends at a question, a review or running work is counted there. A step that is only later is not stuck.
2. A step may come after one of any map of its board.
3. An answered row that its board still lists is called just that, folded, last.
4. When the boards say neither a length nor what waits, the page says how many matters could be ranked.
5. Further links of a row, and the numbers of pull requests and issues, are shown. The time picker moved below the card.

Measured again: 223, 207, 117 and 445 words. By the numbers committed above this **misses two limits by one word each**
(answer three: at most 206; all: at most 444) and breaks the limit of 207 words for task 1, because the twelve numbers
the readers asked for are read there. One of two readers also missed one of the three most urgent. Taken strictly, the
hypothesis is refuted on these points. The page was not shortened to pass.

**Note of 2026-12-23, after a second reader of the code tried to break it.** Seven faults were found and fixed after the
measures above. The two that change what is read: a question two boards ask shows that the other board has more to say, and
boards that recommend different answers are answered apart. Measured again: 223, **215**, 117 and **458** words. The two
limits missed by one word before (206 and 444) are now missed by 9 and 14. Nothing was shortened to pass.

**Another page to compare with, named after all measures were known.** The simplest page that could do: one list of every
open row with title, board and link, reviews of one pull request joined, what is on hold below, no order and no further
text (`mockups/simple.html`, made by `simple.py`). It is measured like the others. *If fresh readers do as well with
`reading_test/pages/simple.txt` as with `inbox.txt`, the simple page is the one to recommend.*

**Note of 2026-12-23, after four fresh readers and a second run on real boards.** The simple page is refuted as the one
to recommend: its two readers named 1 and 2 of the three most urgent, those of the inbox all three. The sample's answers
had a shape no real board has, so on real boards every answer counted as empty; found only there, and fixed. The page now
also says for how many matters its order rests on known facts. Measured again: 228, **221**, 128 and **478** words, so the
two limits missed before (206 and 444) are missed by 15 and 34.
