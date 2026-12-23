# Found work: report

2026-12-23, corrected the same afternoon after a fresh judge had read it: the first version
undercounted what the single agent repeated, called unread test runs a "no", and recommended
something nobody had measured. The raw data and the scripts are beside it.

**In short:** the loop finds real, new work every time, and what it builds is as ready to merge
as real pull requests. But for each new change that is ready to merge it needs about 4 times
the tokens of one agent working in one go; the limit written down before the first round was
2 times. **Drop the loop as built; land what it found.**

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
  18 changes, and copy the text at the end back into a session. Ten minutes for the
  summaries; reading the changes takes longer. Your answers are the measure this experiment
  lacks.
- Run the loop: follow [LOOP.md](LOOP.md) (88 lines) with [accept.py](accept.py) (219 lines
  of code). It needs a clone with its full history.
- Recompute the numbers:
  `uv run --frozen --all-packages experiments/found_work/measure.py`.

## What came out

All 12 planned rounds ran; 11 changes were kept, 1 was thrown away. Before them, 7 of 11
already known bugs were repaired to settle the wording. Two *readers* (fresh agents that saw
only pull request texts and changes, mixed and without their origin) judged all 40 changes.

| | loop | one agent | real merged pull requests |
|---|---|---|---|
| changes | 11 | 11 | 11 |
| both readers would merge as it is | 10 = 91% | 11 = 100% | 7 = 64% |
| not new: on the record, or in an open pull request | 0 of 12 found | 5 = 45% | - |
| new and both would merge | 10 | 6 | - |
| mean worth, 0 to 3; of the new ones only | 2.27; 2.27 | 1.73; 1.50 | 1.95 |
| mean size in lines, tests included | 236 | 79 | 232 |
| tokens for each change | 472,000 | 74,000 | - |
| **tokens for each new change both would merge** | **519,000** | **135,000** | - |
| tokens for each point of worth in new changes | 208,000 | 90,000 | - |
| agents' minutes for each change | 18 | 2.4 | - |

- With 11 changes a share is about 25 points uncertain either way.
- A **token** is a piece of a word. Counted are those an agent reads for the first time or
  writes, not the repeated reading of what it already holds. The loop's count holds finders,
  builders and judges, also of the round thrown away. Left out on both sides: the readers and
  the session that led everything, which did more for the loop (accept check, proofs, record).
- The single agent made 14 commits before it was stopped; compared are its first 11, and its
  810,693 tokens stop at the 11th.
- Its five that are not new: 1 repeats a bug on the record, 2, 9 and 10 were in open pull
  requests, and 3 is in #654, opened 49 seconds after its commit. Nobody had told it of the
  record or the pull requests.

| Written down before | Result |
|---|---|
| H1: at least 80% ready to merge, at most 10 points below real ones | **holds**: 91% against 64% |
| H2: at most 1 in 10 findings wasted | **holds as far as checked**: 0 of 12 (could still be up to 24%); see the check's gap below |
| H3: worth falls by at most a quarter | **holds**: 2.33 in the first half (6 changes), 2.20 in the second (5) |
| H4: missing capabilities are found too, and are worth no less | **refuted by a little**: 4 of 4 rounds gave a kept one, but worth 2.12 (4 changes) against 2.36 for bugs (7) |
| H5: at most 400,000 tokens and 20 minutes for each | **refuted**: 472,000 tokens; 18 minutes is within it |
| H6: it ends by itself | **not seen**: no agent ever answered "nothing", nor did the single agent, stopped after 14 commits |
| Loop against one agent: better in something, worse in nothing, at most twice the cost | **refuted**: more worth and less waste, but 7 times the tokens for each change both would merge, 3.8 times counting only new ones |

H3 and H4 compare groups of 4 to 7 changes: they show that nothing collapsed, not more.

**The two sides did not get the same task.** The finders were told to choose what hurts most,
to prefer what has happened, and what is already in work. The single agent was told only to
find, prove and fix. The gap in worth and in waste may come from those sentences alone, not
from the loop.

**What kind of thing is found.** The loop's finds are mostly wrong answers somebody acts on
("clean" for a pull request nothing tested, "ready to start" for a blocked item), then missing
commands; 8 of the 11 had already happened in this repository. The single agent found mostly
crashes on unusual input. The loop did not run dry in 12 rounds.

**Did the loop's parts earn their place?**

- The **accept check** refused 4 of the 11 known bugs, but none of the rounds' findings: the
  finders, told of it, looked themselves. Of the single agent's changes it catches 3 of the 4
  that were in work.
- The **judge** threw away one repair that did not repair, but kept two with a fault: one was
  found before landing; the other (record 18) **both** readers found. Both are repaired.
- The **record** kept the loop from repeating itself; the single agent, without it, repaired
  one bug again that was already on it.

**Already of use:** seven of the 18 changes landed on main in #664, one of them from the
rounds: without it, features landing in a batch would have been released as mere patches.

## What it does not do

- It never opens, merges or changes a pull request, and it does not decide for you.
- Readers, judges and finders are agents that may share one taste; the two readers agreed on
  39 of 40. That they agree does not show that you do.
- **The check says "no" where it should say "not checked".** Where an open pull request conflicts
  with main, it runs today's tests on that pull request's old code; if they do not even load
  there, it takes that for "does not repair it". 72 of the 76 open pull requests from before
  20 December conflict. I ran the rounds' open changes again on every open pull request that
  touches the same files, 164 pairs: in 126 the tests did not load, in 38 they ran and failed.
  So for those 126 "none repairs it" is **not checked**. A fresh judge searched by title, file
  and keyword instead and found none that repairs what the loop found. A repair made in another file is missed as well.
- `accept.py` has two more holes: a finding that names no expected failure passes as proven, as
  does one naming two tests of which one passes already; and a place written with one colon
  matches no pull request and is accepted.
- The readers may have guessed the groups: all of the loop's texts have bold headings of one
  kind, none of the single agent's has, and of the real ones 7.
- The builders of the known bugs got a few extra hints; they are not in the numbers above. The
  session that ran the loop also wrote this report.
- One of the single agent's 11 changes needs another one of them; all others stand alone.

## Recommendation: drop the loop as built, land what it found

1. **The 11 open changes** on `experiment/found-work-changes`, one pull request each, after the
   reader who has them now. Record 18 takes its repair `592df3497` with it; record 10 waits for
   the owner. On main at `9217be82a` all apply alone except record 14, which conflicts, and
   record 17, for which `data/patches/17.patch` applies. Together they passed every package's
   tests on main at `e7ba5a8c3`, except one that fails without them too; not run on the newer
   main.
2. **"This test fails on main" as a basstler command** (about 200 lines), after two repairs:
   an expected failure must be given, and every named test must fail.
3. Not yet: "no open pull request repairs it". It first needs a third answer, "could not run
   on #N".

**One guess, to be measured once:** one agent in one go, given the finder's text, the record and
the titles of the open pull requests. It is the cheapest test of whether those sentences, not
the loop, made the difference. If it brings as much new work and worth as the loop, nothing
else of the loop is needed.

## Left for after 25 December

- Your answers from the page, held against the readers'.
- That one measured run of the single agent, and whether it ever says "nothing".

Refused commands: none.
