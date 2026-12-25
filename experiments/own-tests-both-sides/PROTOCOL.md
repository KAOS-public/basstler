# A pull request's own tests on both sides: protocol

Written and pushed before anything was built. The numbers below are never changed; a
deviation is noted at the end of this file, with its date and reason.

## Problem

A reviewer reads what a pull request says it changes, and a diff. Neither shows the change
happening. The pull request's own new and changed tests do: they were written to show it. But
a reviewer sees them only as more lines to read, all green.

## Hypothesis

Running only the tests a pull request adds or changes, on the code before it (*base*) and
after it (*head*), and showing what came back differently, tells a reviewer something true
that the diff does not show at once, within minutes, and without misleading.

Two ways are built and compared on the same pull requests:

- **Plain**: per test, what pytest itself says on each side: passed, the check that failed with
  its two values, or the error. Nothing is recorded inside the program.
- **Values**: plain, and for each changed function those tests call, what the same call gave
  back before and after.

**Plain wins unless Values is better by the margin in measure 5**, because it is far less code.

## Where the idea comes from

An independent judge of the experiment behaviour-diff ran the own tests of three pull requests
by hand and saw the right difference in all three. They were chosen after the result was known,
so that is no proof. Known ways to fail, from two judges:

- the test cannot be loaded on the base, because a name, file, option or command is new there;
- a test fails on the base for another reason than the change: a base class that is missing, a
  missing file, a child process that fails because its command does not exist yet;
- "same" was said of functions whose behaviour did change;
- values read as equal: 3 and 3.0, 1 and True, generators and functions that are returned,
  deeply nested values, the state of a module, texts that hold a time;
- values read as different by chance: the order of a set, random choices, temporary paths,
  the project's own version number.

## What the tool may say

One line for each new or changed test function, and it is exactly one of:

- **Different**: the test runs on both sides up to its own check, and the check comes out
  differently. Both results are shown.
- **Raised before**: on the base, code of the program that already existed raised an error, and
  the test passes on the head. The error is shown.
- **New**: the test needs something the base does not have. The page names that thing, and shows
  what the head does with it. It never says what the base "did".
- **No difference seen**: the test passes on both sides. The page never says "same behaviour".
- **Not known**: anything else, with the reason: out of time, fails on the head, a child process
  failed, two runs of one side disagree.

Changed functions that none of these tests calls are listed openly.

## Sample

- Tuning, the only pull requests looked at while building: merged ones numbered 498 to 520.
- Held out: the 32 in `held-out.json`, drawn by `draw.py` from the merged pull requests that no
  earlier experiment measured: all 16 above #560 that change Python code and tests, and 16 of 24
  from #350 to #497. They are measured in the order given there, so that a stop leaves a
  random part.
- Base is the merge commit's first parent, head is the merge commit.
- The tool is frozen in a commit before the first held-out run. A crash may be repaired
  afterwards; results before and after the repair are then both reported.

## Measures and success numbers

1. **It has something to show.** Share of the held-out pull requests with at least one correct
   *Different* or *Raised before*. Success: at least 50%.
2. **It is right.** Of at least 60 lines drawn at random with a seed, at least 30 of them
   *Different* or *Raised before* (all of them if fewer exist), the share whose label and stated
   cause are right, checked by running the test by hand on both sides. Success: at least 95%, and
   no wrong *Different* or *Raised before*.
3. **It is not fooled.** Every known way to fail listed above is written as a small case, with a
   test. Success: all give the right label or *Not known*.
4. **It is quick.** Wall time on 4 cores, with the machine's load beside it, environments already
   installed. Success: half of the pull requests under 2 minutes, nine in ten under 5.
5. **It helps a reviewer.** For each held-out pull request a fresh reader, who knows neither this
   text nor who made the page, gets the description and the diff, writes down what the program now
   does differently, then sees the page and says: *tells something true and useful that I had not
   seen*, *nothing new*, or *misleads*. Each claim is checked against the code by another
   reader. Success: useful on at least 40%, misleading on at most 5%. In behaviour-diff
   the judge found 4 of 15 useful and 6 of 15 misleading.
   Plain and Values are read by different readers. **Values is worth its code only if it is
   useful on at least 15 percentage points more pull requests, and misleads no more often.**

Every share is given with its 95% interval. Every script that measures has a control: a case with a known
difference that it must report, run and stored before its result is believed.

## What refutes it

Missing measure 1, 2 or 5 refutes the idea in this form. Missing 3 or 4 alone calls for a
repair and is reported as missed.

## Limits set beforehand

- Python and pytest only. Code of a pull request is run, so only on a machine without secrets.
- Plain is to stay under 1,200 lines without its tests. If it does not, the report says so.
- The readers are language models, not people. The report says so.

## Deviations

- 2026-12-25: The drawn lines of measure 2 held no *Different* or *Raised before* of #422, #478
  and #642, and none of #407, which had crashed. Measure 1 needs a *correct* one, so all 11 of
  theirs were checked by hand too. They count for measure 1 only, never for measure 2.
- 2026-12-25: The readers of #407 saw the page made after its crash was repaired, since there
  was none before.
