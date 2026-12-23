# Plan forecast: hypotheses, written before the forecast was built or measured

Committed 2026-12-23, before any forecast existed. This file is not edited afterwards;
later remarks are added at the end, dated.

## Problem

The owner of about 50 plans cannot say when a plan will be done, whether a target date
holds (issue 448), or which of the 84 open pull requests to review first so that the most
other work can go on. The recommender ranks by rules, and its order was never compared
with what happened.

## Idea

Play the rest of the work through a few thousand times. Every played day copies a
stretch of real past days of this repository: how many pull requests were opened and how
many merged. Which pull request merges depends on what is really open, how long it has
been open, and what it waits on. Two answers come out of it:

1. `basstler plan forecast <plan>`: the day by which the plan is done in half of the
   runs and in 9 of 10, the items that decide it, and whether a target date holds.
2. `basstler plan review-next`: for each open pull request, how much waiting it removes
   from the rest of the work per line that has to be read.

## Words

- **Item**: a step of a plan in `plan.yaml`. It has *landed* once its pull request merged.
- **Forecast date**: a past midnight (UTC) the forecast is made at. It may use only plan
  files committed before it, and pull requests as they stood then.
- **Known work** at a forecast date: every item the plans held then that had not landed
  and was not deferred, and every pull request open then.
- **Simple guess**: the same number per week as in the 14 days before the forecast date.
- **9-of-10 statement**: what holds in at least 9 of 10 runs. For a count, "at least n
  merge within these days"; for a plan, "it is done by this day".

## Data

- The 450 pull requests of KAOS-public/basstler (opened, merged and closed times, lines
  changed, base), from the GitHub REST API.
- About 1,400 commits to `plan.yaml` files on `claude/personal-notes`, 2026-10-18 to
  2026-12-23. The repository was named `AbdelrhmanBassiouny/basstler`, then
  `KAOS-repositories/basstler`, before its present name; items of the three names count,
  items of any other repository do not.

Known limits before starting: about nine weeks of history hold only five separate 14-day
windows, so forecast dates a day apart are not independent. How big a pull request was
at a past date is not recorded; its final size stands in, for every order alike. What
I had seen when writing this: how many pull requests were opened and merged each day, and
how many items the plans held. I had seen no forecast error.

## Protocol

- Forecast dates: every day from 2026-11-02 to the last day whose window closes before
  2026-12-23.
- **Development dates**, up to and including 2026-11-22: every choice in the model is made
  on these.
- **Test dates**, from 2026-11-23: computed once the model is fixed. The success numbers
  are judged on these. Both are reported.

## Hypotheses, and the numbers that count as success

**H1, the 9-of-10 statements are honest.** On the test dates:
- merges of the whole repository within 7 and within 14 days: the statement comes true
  for 80 to 97 percent of the forecast dates, each horizon on its own;
- plans finishing: over all pairs of a forecast date and a plan with open items whose
  9-of-10 day lies before 2026-12-23, the items known at the forecast date had all landed
  or been taken out of the plans by that day in 80 to 97 percent of the pairs.

**H2, better than the simple guess.** On the test dates the median absolute error of the
middle forecast is at least a quarter smaller than that of the simple guess, for
- merges of the whole repository within 7 and within 14 days;
- items landed per plan within 14 days, over plans where the guess or the truth is not
  zero.

**H3, the review order frees more work.** At each forecast date take the pull requests
open then, and as reading budget the lines of those of them that really merged within the
next 14 days. Walk each order until the budget is used; a stacked pull request can only be
read after what it waits on. An item or pull request is *freed* once everything it waits
on has merged. Success: over the test dates together, the review-next order frees more per
1,000 lines read than each of
- the order the pull requests were really merged in,
- oldest first,
- smallest first.

To guard against winning only by definition, two more comparisons are reported and
decide the recommendation, not H3 itself: the same count over only those freed items that
really landed later, and the plain rule "most waiting items per line" without any
simulation. If the plain rule does as well, the simulation is not needed for this answer.

**H4, the command knows when it is worthless.** The command replays its own forecasts over
the past weeks and prints no date when they were not honest. Success: on the test dates the
forecasts it lets through come true in 80 to 97 percent, and those it withholds are wrong
more often than those.

## What would refute them

- H1: a share under 80 percent (too sure of itself) or over 97 percent (too vague to use).
- H2: an error not at least a quarter smaller at either horizon, or for plans.
- H3: any of the three orders frees as much or more.
- H4: withheld forecasts come true as often as the printed ones, or the check withholds
  everything, which would mean there is no usable forecast.

A hypothesis with fewer than 10 decided cases on the test dates is reported as not
decided, not as confirmed.

## Notes added later

**2026-12-23, before the test dates were run.**

- The model was chosen on the forecast dates of 2 to 22 November alone and is frozen from
  here on: the package `basstler.recommender.forecast` as first committed.
- H4 is judged with the check the command uses. It replays the forecasts of *single steps*
  over the last 28 days, because whole plans too rarely get a 9-of-10 date within the 60
  days played to judge by.
- To see that the command runs, it was run once on today's plans. It printed no date:
  of 37 earlier 9-of-10 dates of the last weeks only 12 had come true. That is a look at
  part of the test period before the test run. Nothing in the model was changed after it.

**2026-12-23, after the test dates were run.** H1 held at 7 days and failed at 14; whole
plans were not decided. H2 and H4 failed. H3 held, but the plain rule did better than the
simulation. `REPORT.md` has the numbers. `measure.py` was run a second time only to add how
many merged pull requests were already open; every other number stayed the same.

**2026-12-23, before the comparison with the existing recommender was run.** The problem
statement asked how the recommender's own order compares with what happened, and the first
run left that out.

*What this can show.* The experiment's judge already tried orders 3 and 4 below on these
same days, and the result of order 2 is known. So the comparison can only suggest an order,
not prove one. A proof needs days that have not happened yet.

*Orders*, each asked anew after every pull request read:
1. **The existing recommender**: its own ranking code (`basstler.recommender.work_ranker`)
   on the plans of that day, with each item's kind, the items waiting on it, the size bucket
   and whether the pull request had been reviewed before that day. Not recorded for past
   days, so taken as equal for every pull request: draft or not, checks, open review
   threads, conflicts. The kind order and size buckets are those of the repository's own
   test policy (`ranking.yaml`), because a person's policy is not published here. A pull
   request it never lists, because no plan item in work names it, comes last, smallest first.
2. **Plain count**: most steps waiting per line, directly or through others.
3. **Direct count**: most steps waiting directly per line.
4. **Smallest that anything waits on**: then the smallest of the rest.

Random order, 100 draws a day, is shown as the floor.

*Walk*: as for H3, on the 17 test dates, but a pull request larger than the rest of the
budget is skipped instead of ending the walk. Sizes are final sizes.

*Judged by* the steps freed on each day, counted as days won, equal and lost, and by the
number of *different* steps freed over all days, because the same step is freed on many
neighbouring days. The rate per 1,000 lines is shown and does not decide.

*A clear winner over the recommender* frees more on at least twice as many days as it frees
fewer, both on the days to 30 November and on those after it, and frees at least a quarter
more different steps. The overall winner must also free at least as many different steps as
each other order, and win at least as many days as it loses against each.
*Not worse than the recommender*: wins at least as many days as it loses, and frees at least
as many different steps. If no order clearly wins, the simplest one that is not worse is
recommended, simplest meaning 4, then 3, then 2; if none is, nothing is recommended.

**2026-12-23, also before that comparison was run.** One more order is walked beside the
four, only to answer whether the recommender should count stacked pull requests as waiting
work: the existing recommender, where a pull request merging into another open one's branch
waits on it too. It takes no part in choosing the winner.

**2026-12-23, after the comparison with the existing recommender was run.** No order clearly
wins. Orders 2, 3 and 4 freed more steps than the recommender on 9, 10 and 10 of the 17 days
and fewer on none, in both halves, but 35, 41 and 36 different steps against its 35, where a
clear winner needed 44. By the rule above order 4, the smallest that anything waits on, is
recommended. Two things found afterwards speak for caution: on the 21 days to 22 November,
which the rule did not count, order 4 freed fewer steps than the recommender on 7 days and
more on none; and at most 4 of the steps any order freed have landed. Counting stacked pull
requests in the recommender freed the same number of steps on each of the 17 days.

*Corrections.* The first report blamed the wrong dates on most merges coming from work opened
later. That was as true on the development dates. What changed is that open pull requests
stopped merging. The kept data holds 453 pull requests, not 450, of which 87 were open when
it was read, not 84.
`measure.py` was run again with the new orders; every number of the first run stayed the same.
