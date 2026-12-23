# Plan forecast: a finish date for plans, and what to review next

**Result: drop the forecast. Keep one part of it, a plain count that says which pull
request to review next.** The finish dates were wrong far too often. The review order
beat the usual orders, but a plain count without any simulation beat it too.

## Problem

There are about 50 plans and 84 open pull requests. Nobody can say when a plan will be
done, whether a target date holds, or which pull request to review first so that the most
other work can go on.

## Idea

Play the open work through 1,000 times. Each played day copies real past days, so busy and
quiet weeks both occur. A *step* is a plan item or an open pull request, and it can land
only after the steps it waits on. From these runs come a finish date and, for each open
pull request, how much earlier the waiting steps land if it is merged now.

## Try it

On this branch, after `uv sync`:

```
uv run basstler plan review-next                 # about 50 seconds
uv run basstler plan forecast plan-graph         # about 20 seconds; prints no date today
```

`forecast.html` shows the same for every plan, beside how the method did on past days.

## Measured

Each forecast was made for a past day with only what was known then. The model was chosen on
2 to 22 November. The numbers below are from 23 November on, run once after the model was
fixed. The success numbers were committed before anything was built (`HYPOTHESIS.md`).

| What had to hold | Needed | Measured | |
|---|---|---|---|
| **H1** "At least this many merge within 7 days", said by 9 of 10 runs, comes true | 80 to 97% | 83% (20 of 24 days) | held |
| the same within 14 days | 80 to 97% | 65% (11 of 17 days) | **failed** |
| "The plan is done by this day", said by 9 of 10 runs | 80 to 97% | no such date ever fell due | not decided |
| **H2** Typical error against the simple guess, 7 days | a quarter smaller | 9 against 5 merges | **failed** |
| the same, 14 days | a quarter smaller | 21 against 17 merges | **failed** |
| the same, items landed per plan in 14 days | a quarter smaller | 1 against 1 item | **failed** |
| **H3** Steps set free per 1,000 lines read, against each other order | more than all three | 0.80 against 0.60, 0.36, 0.32 | held |
| **H4** Dates the command lets through come true | 80 to 97% | 31% (28 of 89) | **failed** |
| dates it holds back are wrong more often | yes | no: 43% true (10 of 23) | **failed** |

- *Typical error* is the median: half of the errors are smaller. The *simple guess* is that
  as much merges as in the 14 days before. On the *average* error per plan the forecast did
  better, 1.1 against 2.2 items, but the median was the number named in advance.
- *Set free* means everything the step waited on has merged. The other orders in H3 are
  smallest first, the real merge order, and oldest first. Every order got the same number
  of lines at most.
- H4 is measured on dates for single steps, because no date for a whole plan fell due.

### Two checks announced beforehand, which decide the recommendation

- **The simulation is not needed for the review order.** Ranking by "most steps waiting, per
  line to read" set free 0.93 per 1,000 lines, more than the simulation's 0.80.
- **Set free is not landed.** Of the steps set free, almost none had landed by 23 December:
  4 for the real order, 0 for `review-next`, 1 for the plain count. So this shows which
  order opens the way for more work, not that more work then gets done.

### Why the dates fail

Of the 810 merges counted in the 14-day windows, only 69 were of pull requests already open
on the forecast day. Most of what merges is work opened later, so the open work says little
about it. This was found after the test and was not predicted.

### The command does not always know when it is wrong

It replays its own earlier dates and prints none when fewer than 80% came true. Today it
holds back: 12 of 37 came true. But the check needs weeks to notice a change. It would have
printed dates on 13 of the 30 test days, and most of those were wrong.

## What it does not do

- It is based on nine weeks, so there are only a few separate 14-day windows. Days next to
  each other share most of their data.
- The size of a pull request on a past day is not recorded. Its final size stands in, for
  every order alike.
- A merged pull request's earlier base branch is not known, so past stacks come only from
  the plans' `depends_on`.
- Dates that had already fallen due are the near ones. Dates further away could not be
  checked.
- Goals are not on `main`, so a goal is given as the names of its plans or items.
- Items of other repositories are left out.

## Recommendation

**Drop `basstler plan forecast`,** and do not put target dates on it. Issue 448 can still
show target dates, but not a computed "on track".

**Land the plain review order,** as three small pull requests:

1. Read the open pull requests with their size and base branch, so that stacks count as
   waiting too.
2. Count for each open pull request how many steps wait on it. The recommender's
   `DependentItems` already does this for plan items; add the stacks.
3. `basstler plan review-next`: rank by steps waiting per line, one plain line of reason
   each. No simulation.

Before relying on it, check after a few weeks whether steps set free this way really land.

## Files

- `HYPOTHESIS.md`: the success numbers, committed first, with dated notes at the end.
- `data/pull_requests.jsonl`: the pull requests as read on 23 December. The plans are read
  from the public branch `claude/personal-notes` at the commit named in `measure.py`.
- `measure.py` writes one row for every forecast into `results/`; `judge.py` computes every
  number above from them, printed in `results/numbers.txt`; `make_page.py` writes the page.
