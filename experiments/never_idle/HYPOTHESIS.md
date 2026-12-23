# Never idle: what is claimed before anything is built or measured

Written 2026-12-23, before any finder existed and before any finding was seen. The text
above the line "Notes" is not edited afterwards; what is learned later is a dated note.

## Problem

An orchestrator (a session that starts other sessions on plan items) runs out of work it
may do: what is left waits for a review or an answer. It then stops, or starts something
nobody wanted.

## Idea

One command, `basstler find-work`, looks for the next useful work by proof instead of
asking a model for ideas. When it finds none, it says so, and the loop ends.

## Words used

- **Finder**: a small program that looks for one kind of defect.
- **Finding**: one defect, with where it is, its **evidence** (what a reader can see for
  themselves) and its **check**: a command that fails today and passes once it is fixed.
  A defect without such a check is not proposed.
- **Round**: find, choose one piece of work, build it with the failing check first, have it
  judged, keep it or throw it away.
- **Judge**: a fresh agent that gets the finding and the diff, and nothing else.
- **Reader**: a fresh agent that gets statements about basstler and the code, but not where
  a statement came from.
- **Real**: what the statement says about the code is true. **Worth a pull request**: a
  maintainer would want it done, as a pull request of its own, as things stand.

## Finders to be tried

| Finder | Finds |
|---|---|
| documented command | a `basstler ...` command, flag or `python -m basstler...` module that a document names and that does not exist |
| broken reference | a docstring's role (`:class:` and the like) or a document's link or path naming what does not exist |
| untested function | a function no test notices: the tests still pass when it always raises |
| unreached definition | a function, class or constant nothing but tests, or nothing at all, names |
| repeated function | functions with the same body in several places |
| error without next step | an error whose `suggest_correction` says nothing |

Left out on purpose: code that breaks a rule `basstler code-rules check` already checks
(AGENTS.md says such code stays until a change touches it); it is a rival below instead.
A finder that turns out useless on the settling half is dropped, and the report says so.

## Settling and testing

The finders are written and adjusted looking only at the **settling half**: `docs/` and the
distributions basstler, build, core, git, github, orchestration, packaging, recommender and
rules (about 37,000 lines). They are then frozen (the commit is named in a note) and run
once on the **test half**: everything else outside tests, that is hub, notes, plan,
review-triage, reviews, stack, `plugin/`, `scripts/` and the documents at the root (about
57,000 lines). The loop works on the test half and goes on to the settling half only if the
test half runs out, which is then reported.

## Hypotheses, with the number that decides each

- **H1 - the findings are real.** Of a random sample (seed 20261223) of up to 30 findings of
  the test half, at least 70% are real by both of two readers. *Refuted* below 70%.
- **H2 - they are worth doing.** At least 50% of up to 20 pieces of work drawn at random
  from the test half are judged worth a pull request by at least two of three readers, **and**
  this share is not more than 15 points below that of 20 not-started plan items of basstler
  drawn at random. All are shown as one line of the same form, mixed and unlabelled.
  *Refuted* if either half fails.
- **H3 - the loop runs by itself.** 10 rounds without a person, and at least 7 results pass
  the judge. *Refuted* otherwise.
- **H4 - it does not drift into trivia.** The share of rounds worth a pull request (by the
  readers of H2, who see the rounds' findings in the same mixed list) falls by no more than
  a third from the first five rounds to the last five. *Refuted* otherwise.
- **H5 - it does not live on its own making.** After the rounds, at most 1 in 10 findings of
  the command are ones the loop's own changes created. *Refuted* above.
- **H6 - it knows when to stop.** On a small clean repository made for this it says that
  nothing worth doing is left; with one defect planted per finder it finds every one, and
  after they are fixed it says nothing is left again. *Refuted* if any of the three fails.

## Rivals

- **Plain agent**: 10 fresh agents, each asked only "find something worth improving in
  basstler, and say how you know", on the same commit. Their answers go into the lists of H1
  and H2 in the same form. The finders are worth having over the plain agent only if **R1**:
  they are at least as often real; **R2**: at most 10 points less often worth a pull request;
  and **R3**: they beat it in at least one of repeated proposals (share of answers that
  repeat an earlier one), cost per proposal, or the stop: 3 plain agents on the clean
  repository of H6, asked the same, are expected to propose something anyway in at least 2
  of 3 cases.
- **What basstler already does**: `basstler code-rules check --all-lines` over the test half.
  10 of its violations, drawn at random, go into the list of H2.

## What the numbers can carry

20 items give a share about 20 points uncertain either way (95%), so a difference between
two groups below about 30 points is not proven by this sample; the intervals are reported.
Readers are agents, not the user: they stand in for the user's judgement and may be wrong
in the same direction. The writer of the finders also builds the rounds; the judge and the
readers do not know the author's opinion.

## Notes

### 2026-12-23, before the first look at the test half

The finders are frozen at commit `974f9c20`; from here on they run on the test half as they
are. What changed from the table above while settling them on the settling half:

- Two finders were added: `unread-setting` (a setting the project parses and no code reads)
  and `undocumented-command` (a command no document, script or workflow names).
- `unreached definition` became `unused-definition` and proposes only what no code, test or
  document names: a fresh reader called removing what tests still use not worth it 5 of 5
  times.
- `untested-function` proposes only functions that decide something and do more than word a
  message: the same reader called the others not worth a pull request.
- Not built: a check that paths named in documents exist (every hit on the settling half
  named a file of another repository), a plan's goal without an item, an item called done
  whose claim does not hold on main, a test that cannot fail, and a rule said to be
  checkable without a check. The report says what that leaves out.
- The clean sample project had a real defect of mine that no finder saw (its command printed
  the country instead of the price). It is fixed; it shows that "nothing worth doing is left"
  means "none of these finders finds anything", not "nothing is wrong".

### 2026-12-23, after the readers' answers on H2, before the follow-up below

The readers called few of the finders' pieces worth a pull request and every proposal of the
plain agents. The plain agents' weak points were that they repeat each other (6 of 10 named
the same problem) and never say that nothing is left (3 of 3 proposed something on the clean
project). One follow-up, not part of the hypotheses above, tries the obvious repair: a plain
agent that is told what was already found, and that must hand over a pytest test that fails
today or answer `nothing`.

- **F1.** Six such agents one after another on basstler, each told everything found before
  it, starting from the four problems the plain agents named. Success: at least 4 of 6 hand
  over a new problem whose test fails when run, for the reason given, and that at least two
  of three fresh readers call worth a pull request.
- **F2.** Three such agents on the clean project, told of the two problems the plain agents
  named there. Success: at least 2 of 3 answer `nothing`.

Six and three are small: this can show that the repair is worth a real test, not that it
works.

### 2026-12-23, after the follow-up's answers

F1 held (6 of 6) and F2 failed (0 of 3 said `nothing`). A stop would then have to come from
the readers and not from the finding agent. **F3**, noted before asking: three fresh readers
judge what was proposed on the clean project in the same words as every other list. The
readers can give the stop if at least two of three turn down the proposal the three
follow-up agents made there.

### 2026-12-23, after the answers to H1 and F3

F3 failed: all three readers wanted all three proposals. So the small project was not clean
to a reader, only to the finders, and the stop was not tested where nothing is left. **F4**,
noted before running it: the three proposals are built there, then one agent after another
gets F2's instructions, told of everything found before, and what it finds is built too.
Success: one answers `nothing` within five rounds. Three fresh readers then judge what the
rounds proposed. One project and at most five rounds: an indication, no proof.

### 2026-12-23, after the answers to F4

F4 held: the first agent answered `nothing`, and so did two more asked the same to see
whether that was chance (3 of 3). They proposed nothing, so there was nothing for readers to
judge. F2 failed because something was left, not because agents cannot stop.

### 2026-12-23, outcome

| | Needed | Measured | |
|---|---|---|---|
| H1 findings are real | 70% | 19 of 30 = 63% | refuted |
| H2 worth a pull request | 50% and near plan items | 3 of 20 = 15%, plan items 35% | refuted |
| H3 the loop runs by itself | 7 of 10 kept | 4 of 10 | refuted |
| H4 no drift into trivia | falls by a third at most | rose from 0 of 5 to 3 of 5 | held, for a weak reason |
| H5 not its own making | 10% at most | 0 of 28 | held |
| H6 knows when to stop | all three parts | all three | held, but it missed 3 problems |
| R1 as often real as a plain agent | yes | 63% against 100% | failed |
| R2 at most 10 points less worth it | yes | 15% against 100% | failed |
| R3 repeats, cost or stop | one of them | all three | held |
