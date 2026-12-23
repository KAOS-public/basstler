# Landing pull requests in batches: the hypothesis

Written 23 December 2026, before anything was built or measured. This file is not edited
afterwards; dated notes are only added at its end.

What was already seen when it was written: the list of merge commits on `main` with their
times (`git log --first-parent`), the workflow files, issue 447 and the description of
pull request 486. No recorded test time and no recorded test result had been read.

## The problem

A pull request is merged only once the tests on `main` have passed for the one merged before
it, which takes about 18 to 20 minutes each time. A day with 29 merges is therefore mostly
waiting. A merge that git finds no conflict in can still break the tests, so the wait cannot
simply be dropped.

## The hypothesis

Merging every ready pull request onto `main` in a scratch copy, testing the result once, and
landing them together:

1. needs **at most half** the hours of waiting for `main`'s tests that landing one by one needs,
   replayed over the real merges of 20 to 23 December 2026, and
2. never lands a combination whose own tests fail.

## Words used

- **Ready**: a pull request's own work is finished, its tests passed, and it is not a draft. The
  replay dates it as the later of two times: the end of the passed test run on its last commit that
  is not merely a merge of `main` into it, and the last time it was marked ready for review.
  Merges of `main` made afterwards are left out, as they are what landing one by one asks for.
- **Own head**: that last commit. **Final head**: the commit that was really merged.
- **Batch**: every ready pull request, tested together once.
- **Culprit**: a pull request without which the batch passes.
- **Waiting hours**: the hours during which landing stands still because a test run has to finish.

## How it is measured

The replay reads GitHub's recorded test runs, never times of this machine.

- *Recorded*: the length of the union of the real `Tests` runs of pushes to `main` in the window; a
  run that was cancelled counts until it was cancelled.
- *One by one, simulated*: the ready pull requests in order of readiness, one test run each.
- *Batches, simulated*: whenever landing is idle, all pull requests ready by then are one batch and
  need one test run. Each run is given the recorded time of a full run on `main`, Windows included,
  although a real batch check may run fewer tests. A batch that fails costs its bisection's runs too.
- Both simulations use the same ready times, the same order and the same time per run.
- Each batch is really merged with git from the pull requests' own heads. One that conflicts is left
  out and becomes ready again only with its final head.
- Where a batch's tree is the tree of a real commit of `main`, the recorded result of that commit
  is its result. Where it is not, its result is *unknown* unless its tests are run here, and it is
  reported as unknown, never as passed.

The culprit search is proven on planted batches, whose tests really run on this machine: known
pairs that merge without a conflict and fail together, pull request 486 with the change behind it
first, among harmless pull requests.

## What counts as success

| Number | Success |
|---|---|
| Waiting hours of batches, divided by those of one by one (simulated both) | at most 0.50 |
| Waiting hours of batches, divided by the recorded ones | at most 0.50 |
| Landed batches whose tree is known to fail | 0 |
| Planted batches in which exactly the culprit is named and dropped | all, at least 3 |
| `land` with a head, base, tree or result that changed since the check | refused every time |

## What refutes it

- Either ratio above 0.50: ready pull requests rarely wait for each other, so there is little to
  batch.
- A landed batch that a full run on the same tree fails, for example because the tests chosen for
  the batch left out the one that fails.
- A planted culprit missed, or a harmless pull request dropped in its place.
- Bisection eating the gain: if so many batches fail that their extra runs bring the ratio above
  0.50.

## Also reported, without a target

How many batches need a bisection, what one culprit costs, the best batch size, how many releases
become one, how many pull requests a red `main` would leave as suspects, the ratio if `main`'s own
run after each landing is waited for as well, and the ratio when a pull request counts as ready only
from its final head.

## Notes added later

**23 December 2026, before any ratio was computed.** The histories of five merged pull requests
(483, 534, 551, 552, 553) were read to find where the times are recorded. In four of the five the
ready mark was set 8 to 10 seconds, or 2 seconds, before the merge, right after `main`'s tests had passed for
the merge before it. The mark is therefore given *because of* the one-by-one queue in these cases, and does
not say when the pull request could have been landed. The success number stays judged by the definition above.
Beside it the replay reports a second ratio, in which a pull request is ready once the tests on its own head
passed, whenever the ready mark was given. That second one is chosen after seeing data and is reported as such.

The three test runs of `main` that failed in the window were also seen: every failed job ran on Windows,
and every Linux job passed.

**23 December 2026, after the first replay.** The first replay gave a ratio of 0.95 by the definition above
and 0.93 when readiness is dated by the tests alone. Point 1 is refuted. Holding landing back so that pull
requests gather was not part of the hypothesis; the replay's rows with a hold were added after seeing this.
The replay dates readiness by the `Tests` workflow alone, as the Windows one of a pull request is skipped
until the ready mark. Correction to the note above: the four marks were set 2 to 9 seconds before the merge.

**23 December 2026, before the case below was run.** A real batch landed on `main` at 09:04 UTC today: pull
request 597, merge `30a3c5dad`, took the unchanged heads of 17 pull requests (555 to 558, 562 to 568, 571, 572,
574 to 577) with one test run and one conflict resolved by hand: 558 and 563 both add a member to `GitOption` in
`packages/git/src/basstler/git/command_options.py`. It is added as a real case, outside the replayed window, so
it changes no number judged above. `land batch` is given the same heads on the `main` just before, `f5622eafe`.

Already seen when this was written: the description above, and that 555, 562 to 568, 571, 572 and 574 to 577 merge
together without a conflict, among 35 open pull requests. Nothing had been read of 597's own commits.

Expected: with the numbers in rising order the command leaves out 563 alone, naming that one file; the other 16 land;
and its tree differs from the landed one only by what 563 brings. If more is left out, or the trees differ elsewhere,
the expectation is wrong and is reported so. The tests are not run again for this case: only merging is compared.

**23 December 2026, before the second real case was run.** Pull request 614, merge `47fd3dade` at 09:37 UTC, landed 17 more
heads in the same hand-made way, on `30a3c5dad`. It is merged with the command in the same way as 597. Already seen: 614's
description, which names one conflict, between 607 and `main` in `packages/hub/tests/conftest.py`. Expected, with the numbers in
rising order: 607 alone is left out, naming that file.

The hand-made batch branch, tested by the pull request's normal runs, is also added as the rival to compare with: it is the
simplest way to land a batch, and it needs none of this code.

The first batch of today's open pull requests whose tests had passed (454, 480, 486, 500, 543) failed two test files. Its culprits
are searched for with those two files alone, as each halving would otherwise run a suite of an hour again.
