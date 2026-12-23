# Claims from runs: protocol

Written and pushed before any building. The numbers below never change; every departure is
added under "Deviations", with its reason.

## Problem

A pull request says "fixes X" and shows green tests. Green says neither that the new test
would have failed before, nor that any test would notice if the changed lines were wrong.
In one recent review 18 deliberate breaks were made in a well-tested change, and 6 went
unnoticed. A reviewer can only believe the tests or try it by hand.

## Hypothesis

Running the tests a change touches on its base and its head, and breaking its changed lines
on purpose, is enough to say in plain words what the tests prove, correctly, in minutes,
without anyone writing a claim and without a language model deciding one.

## What the tool says

`basstler claims <pull request | base head>` writes one page and one JSON document.

- **Fixed**: the head's test, run on the base's code, fails on its own assertion (an
  `assert`, or an expected exception that is not raised), and passes on the head. The
  failing value is shown. Both runs are repeated once and must agree.
- **Crashed before**: as Fixed, but on the base the tested code raises an error instead of
  reaching the assertion, and the error is not about a missing name. Shown apart, and
  *not* counted as Fixed.
- **New**: the test cannot run on the base because a name, parameter, command or file it
  needs does not exist there. Not a fix.
- **Kept**: passes on both and runs a changed line.
- **Weakened**: a test lost an assertion, gained a skip, was removed, or its expected value
  changed together with the code: the base's copy passes on the base and fails on an
  assertion on the head. Such a test is not also counted as Fixed.
- **Not held**: a changed line that tests run, where every one of them still passes when it
  is broken. The break is shown. A changed line no test runs is listed apart as **Not run**.

"The tests a change touches" are those it adds or changes and those that run a changed line.
Test files, their data and `test_support` count as test; all else as code.

## Sample

`data/pull-requests.json`, fixed here. Base is the merge commit's first parent, head the
merge commit.

- *Tuning*: merged, numbers 498 to 520 (19). The only ones looked at while building.
- *Held-out*: merged, numbers 521 to 560 (32). The tool sees them first when measured. #523
  is left out: it touches 813 files mechanically.
- *Bug*: the 20 most recent merged pull requests below 498 labelled `bug` that add or change
  a Python test file. #314 is skipped, as it changes no Python test. No held-out pull
  request carries the label. Used for measure 1 and never to tune, except that the
  tool must be able to start on their older directory layout: whatever is changed for that is
  noted as a deviation.

## Measures and success

1. At least **70%** of the bug pull requests get at least one Fixed. Crashed before is
   reported beside it and does not count.
2. Of all Fixed claims on held-out and bug pull requests, at least **30** drawn at random
   (seed 20261223) and checked by hand: **none is wrong**. Wrong means that the test does not
   fail on the base on an assertion, that it fails for a reason other than the changed code
   (an unstable test, the environment, a file the overlay lacks), or that it fails only
   because something it needs did not exist on the base. I also note, without counting it
   as wrong, whether a reader would call the change a bug fix or a changed behaviour.
3. Of the Not held breaks of the default way of choosing on held-out pull requests, at
   least **30** drawn at random (same seed) and checked by hand: at least **70%** are real
   gaps. Real means that the break changes what a user or caller of the code can observe, and
   that a reviewer would want to know no test notices. A break that changes nothing, or
   only the wording of a log line, is not real.
4. The median held-out pull request takes under **10 minutes** on 4 cores, from the command
   to the page, one pull request at a time, with the package cache warm.

If fewer than 30 claims exist, all are checked and the number is reported.

**Refuted** when any of the four is missed; each is reported as met or refuted by itself,
with a 95% interval (Wilson) for every share.

## Comparisons

- **Ways of choosing the breaks.** (a) all usual breaks on changed lines, with the tests that
  run the line; (b) a few chosen by kind of change. Compared on the same held-out pull
  requests by real gaps per minute, with the hand-checked share as the estimate of real.
- **A reader.** On 10 held-out pull requests drawn with the seed, a language model that sees
  only the diff says for each changed test whether it is Fixed, New or Kept, and for each of
  up to 12 breaks whether a test notices. It answers *before* the runs exist, so no answer
  can leak. Its answers are compared with the runs. It is a comparison and no part
  of the tool.

## Deviations

No measure, number or threshold changed. Made while tuning, before any held-out or bug pull
request was run:

- The sample said 20 tuning pull requests; I had miscounted, the file always held 19.
- "Every test that runs a changed line" is limited by time: test files start to be recorded
  nearest first for a quarter of the 9 minutes, a test is stopped after 30 seconds, and one
  break gets tests of at most 45 recorded seconds. Files left out are counted on the page.
  The whole suite takes over 20 minutes of processor time, so no other way fits measure 4.
- A break is also tried on the tests the change touches and the other tests of the same
  files, as a value cached by an earlier test hides which later tests need the line.
- The breaks only the usual way makes get 3 minutes more after the chosen ones, so both ways
  are compared by what they find per minute and not by all they could find. Which come first
  is spread over the functions.
- Neither way breaks `strict=` of `zip`, `encoding=` or the options of `@dataclass`: they
  change nothing of code that is right on this machine.
- The chosen way flips a `True` or `False` argument and does not also drop it.
- An edit undone without any test noticing is no longer counted as Not held but listed apart
  as "Old code passes". #504, a rewrite, had 34 of them: git options, now named instead of spelled. This
  can only lower what the tool finds; no such edit counts for or against measure 3.
- A condition forced to one value is tried only on tests that take the branch it cuts off.
  When none does, the break is Not run: no run can tell it from the right code.
- The chosen way does not raise the number of a constant outside functions: tests name the
  constant, as they should. The usual way still does.
- The base environment of old pull requests was tried for #244 and #310 with one unrelated
  test file, before the freeze, to see that it starts. Nothing had to be changed for it.

After the freeze, for the older layout only, as the sample allows:

- #292 stopped the run: its projects have no `docs` dependency group, and `uv sync` refuses to
  leave out a group that does not exist. The option is now passed only where the group exists.
  The ten bug pull requests measured before are unaffected. The held-out run had just started
  and was stopped without a result, so no timing overlaps with this repair.
- The time left was cut, by the orchestrator, before any held-out result existed. The held-out
  pull requests are therefore measured in the order of the seeded draw and not by number, and
  only the reader's ten (the first of that draw that have tests and code) with both ways. What
  is measured when the time is up is a random part of the sample; the report says how many.

While checking the claims:

- The held-out runs were to stop at 13:20 UTC and went on to 13:33, for one more pull request. The
  measures 1 to 4 were already refuted, refuted, short of 70% and met before it was added.
- 11 held-out pull requests were measured. They gave 6 Fixed claims and 19 Not held breaks, so with the
  bug group's 12 Fixed claims all 18 and all 19 were checked, not 30 of each.
- The breaks were judged by language models that read the code, in place of a person. Every one judged
  "noticed" was then put in place and the named test run; one judgement was turned round by that.
- 30 breaks of the bug group and all those only the usual way makes were judged as well.
