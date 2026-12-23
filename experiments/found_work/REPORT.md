# Found work: report

2026-12-23. Readable in two minutes; the raw data and the scripts are beside it.

**In short:** the loop finds real work every time, and what it builds is as ready to merge as
real pull requests. But one agent working in one go did about as well for a sixth of the
tokens. By the rule written down before the first round, **the loop is not worth its cost.
Drop the loop; keep its check and its results.**

## The problem

"Always we find things that we want ... that aren't there ... such that the cycle never stops
and never ends and never waits on something that will never be there" - and reviewing and
deciding takes too much of the user's time.

## The idea

Repeat, for as long as it brings something:

1. **Find**: a fresh agent reads the list of what was found before (the *record*) and hands
   over one problem with a test that fails today.
2. **Accept**: a command runs that test on main and on every open pull request that changes
   the same file, and refuses the problem if it is not proven or already repaired.
3. **Build**: the same agent makes the smallest repair.
4. **Judge**: a fresh agent sees only problem and change, and says keep or throw away.

The simplest rival: **one agent** told to do all of it in one go, without record, check or judge.

## How to try it

- Judge the results yourself: open [found.html](found.html), press one button for each of the
  18 changes, and copy the text at the end back into a session. About ten minutes. Your
  answers are the measure this experiment lacks.
- Run the loop: follow [LOOP.md](LOOP.md) (88 lines) with [accept.py](accept.py) (219 lines
  of code). It needs a clone with its full history.
- Recompute the numbers: `python experiments/found_work/measure.py`.

## What came out

All 12 planned rounds ran; 11 changes were kept, 1 was thrown away. Before them, 7 of 11
already known bugs were repaired to settle the wording. Two *readers* (fresh agents that saw
only pull request texts and changes, mixed and without their origin) judged all 40 changes.

| | loop | one agent | real merged pull requests |
|---|---|---|---|
| changes | 11 | 11 | 11 |
| both readers would merge as it is | 10 = 91% | 11 = 100% | 7 = 64% |
| wasted: a duplicate, or already in work | @LOOPWASTE@ | @RIVALWASTE@ | - |
| mean worth, 0 to 3 | 2.27 | 1.73 | 1.95 |
| mean size in lines, tests included | 236 | 79 | 232 |
| tokens for each change | 472,000 | 74,000 | - |
| agents' minutes for each change | 18 | 2.4 | - |

With 11 changes a share is about 25 points uncertain either way.

| Written down before | Result |
|---|---|
| H1: at least 80% ready to merge, at most 10 points below real ones | **holds**: 91% against 64% |
| H2: at most 1 in 10 findings wasted | **holds**: @LOOPWASTE@ (could still be up to 24%) |
| H3: worth falls by at most a quarter | **holds**: 2.33 in the first half, 2.20 in the second |
| H4: missing capabilities are found too, and are worth no less | **refuted by a little**: 4 of 4 rounds gave a kept one, but worth 2.12 against 2.36 for bugs |
| H5: at most 400,000 tokens and 20 minutes for each | **refuted**: 472,000 tokens; 18 minutes is within it |
| H6: it ends by itself | **not seen**: no agent ever answered "nothing", neither here nor the single agent |
| Loop against one agent: better in something, worse in nothing, at most twice the cost | **refuted**: more worth and less waste, but @RATIO@ times the tokens for each change both would merge |

**What kind of thing is found.** The loop's finds are mostly wrong answers that somebody acts
on: "clean" for a pull request nothing tested, "failing" for one that passed, "ready to start"
for a blocked item; then missing commands. It counted how often each happens: 8 of the 11 had
already happened in this repository, one was about to, one had been worked around by hand and
one was only likely.
The single agent found mostly crashes on unusual input. It did not stay with small bugs, and
it did not run dry in 12 rounds.

**Did the loop's parts earn their place?**

- The **accept check** refused 4 of the 11 known bugs, and none of the 12 rounds' findings: the
  finders, told of the check, looked themselves. On the single agent's changes it would have
  caught @RIVALCAUGHT@. So it earns its place exactly where nobody looks.
- The **judge** threw away one repair that did not repair, and kept two with a fault: a release
  that stopped working for a repository without a release (found before landing, repaired), and
  a save that passed although its plan was missing. **Both** readers found that second one; it
  is repaired in a commit of its own (`592df3497`).
- The **record** kept the loop from repeating itself; the single agent, without it, repaired
  one bug that was already on it.

**Already of use:** seven of the changes landed on main in #664. Among them is the most useful
one: features landing in a batch would have been released as mere patches, that very day.

## What it does not do

- It never opens, merges or changes a pull request, and it does not decide for you.
- Readers, judges and finders are agents that may share one taste; the two readers agreed on
  39 of 40. That they agree does not show that you do.
- The check misses a repair made in another file. In the rounds it also missed 41 old open pull
  requests, because this clone held only the latest history; checked again with all of it:
  @RECHECK@.
- The builders of the known bugs got a few extra hints; they are not in the numbers above. The
  session that ran the loop also wrote this report.

## Recommendation: drop the loop, keep three parts

Use **one agent in one go**, with the record at the start, the accept check after each commit,
and one fresh reader at the end who sees only text and change. The parts are measured above;
this combination is not, so its first use should count the same numbers. The small pull
requests it would become:

1. The 11 open changes on `experiment/found-work-changes`, one pull request each (record 18
   takes its repair with it, record 10 waits for the owner). All 11 apply together to main at
   `e7ba5a8c3`@SUITE@.
2. `accept` as a basstler command: "this test fails on main" (about 200 lines).
3. The same for "no open pull request already repairs it" (about 150 lines). Any session can
   use it before starting a repair.
4. A short skill for the one agent, made of the texts in `data/prompts/`.

## Left for after 25 December

- Your answers from the page, held against the readers'.
- The combination recommended above, measured once.
- Whether an agent ever says "nothing" when it goes on for longer.

Refused commands: none.
