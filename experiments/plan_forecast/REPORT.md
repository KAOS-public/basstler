# Plan forecast: a finish date for plans, and what to review next

**Result: drop the forecast and the simulation. No reading order clearly beats the
recommender basstler already has.** The finish dates were wrong far too often. By the rule
set in advance, the one thing left to try is a very simple list: the smallest pull request
that other work waits on, first. The case for it is weak.

## Problem

There are about 50 plans and 87 open pull requests. Nobody can say when a plan will be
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
uv run basstler plan review-next                 # about 75 seconds
uv run basstler plan forecast plan-graph         # about 36 seconds; prints no date today
```

`review-next` still ranks by the simulation, as it was tested. `forecast.html` shows the
outcome, today's plans, and the five pull requests the simple list puts first.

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
| **H3** Steps set free per 1,000 lines read, against each other order | more than all three | 0.80 against 0.60, 0.36, 0.32 | held, but see below |
| **H4** Dates the command lets through come true | 80 to 97% | 31% (28 of 89) | **failed** |
| dates it holds back are wrong more often | yes | no: 43% true (10 of 23) | **failed** |

- *Typical error* is the median: half of the errors are smaller. The *simple guess* is that
  as much merges as in the 14 days before. On the *average* error per plan the forecast did
  better, 1.1 against 2.2 items, but the median was the number named in advance.
- *Set free* means everything the step waited on has been read, as if it had merged.
- H4 is measured on dates for single steps, because no date for a whole plan fell due. The
  112 dates cover only 31 different steps.
- A date also *came true* when the work was taken out of the plans by then: that is 9 of the
  38 that came true. Counting only landed work, 29 of 112 dates held.

### Why the dates fail

**Open pull requests stopped merging.** The model was chosen while they still did.

| | 2 to 22 November | from 23 November |
|---|---|---|
| Of the pull requests open on a day, merged in the next 14 days | 46% (100 of 217) | **8% (69 of 874)** |
| Of the steps without a pull request, landed in the next 14 days | 7% (161 of 2,249) | **2% (89 of 3,765)** |
| Dates for single steps that came true | 73% (111 of 153) | 34% (38 of 112) |

None were open on 5 November, 40 on 25 November and 85 on 23 December. A pull request now
merges at once or hardly at all: of those opened since 8 November 55% merged within a day,
but of those still open after a week only 8% (5 of 66) merged in the next one.

An earlier version of this report blamed the dates on work opened later, which makes up most
merges. That was wrong: it was just as true in early November, when the dates held better.

### The command does not always know when it is wrong

It replays its own earlier dates and prints none when fewer than 80% came true. Today it
holds back: 12 of 37 came true. But the check needs weeks to notice a change. It would have
printed dates on 13 of the 30 test days, and most of those were wrong.

### What H3 is worth

Reading in *random* order sets free 0.40 steps per 1,000 lines. The real merge order (0.36)
and oldest first (0.32) are no better than that, so beating them is only beating chance.
Smallest first is the one real rival. The walk of H3 ends at the first pull request too large
for the lines left. A second one skips it and goes on.

| `review-next` against smallest first | per 1,000 lines | more / equal / fewer, of 17 days | different steps |
|---|---|---|---|
| a too large one ends the walk (H3) | 0.80 against 0.60 | 4 / 7 / 6 | 18 against 24 |
| a too large one is skipped | 0.82 against 0.60 | 13 / 4 / 0 | 25 against 24 |

So in the walk named in advance the lead of `review-next` is not a win by day. The steps are
also few different ones, because the same step is set free on many neighbouring days: the 81
of the plain count (most steps waiting per line) are 28 different ones.

**The simulation is not needed.** The plain count, without any simulation, did as well as
`review-next`: 0.93 against 0.80 per 1,000 lines.

## Against the recommender basstler has

The first version left out this comparison. The orders, the walk and what counts as a clear
winner were written down and pushed before it was run (`HYPOTHESIS.md`). Two of the orders had
been tried on these same days by the experiment's judge, so **this can only suggest, not
prove**. The same 17 test days, a too large pull request is skipped.

| Order | More / equal / fewer than the recommender, days | Different steps set free | Per 1,000 lines | Landed since |
|---|---|---|---|---|
| Existing recommender | | 35 | 0.70 | 4 |
| Plain count: all waiting steps per line | 9 / 8 / 0 | 35 | 0.95 | 1 |
| Direct count: directly waiting steps per line | 10 / 7 / 0 | 41 | 1.03 | 3 |
| Smallest that anything waits on | 10 / 7 / 0 | 36 | 0.94 | 3 |
| *For reference:* `review-next` | 8 / 8 / 1 | 25 | 0.82 | 0 |
| Random | | | 0.45 | |
| What really merged | 0 / 6 / 11 | 28 | 0.36 | 4 |

- **No clear winner.** Each of the three wins enough days, before and after 30 November. But
  a clear winner also had to set free a quarter more different steps, 44, and the best has 41.
- **The rule then names the simplest order that is not worse: the smallest that anything
  waits on.**
- **The earlier days speak against it.** On 2 to 22 November it set free fewer steps than the
  recommender on 7 of 21 days and more on none, though more different ones (48 against 45).
  The rule did not count those days. Over all 38 days it is 10 / 21 / 7, and 81 different
  steps against 72. The direct count has 13 / 24 / 1 and 76.
- **No order led to more landed work.** At most 4 of the steps set free have landed.
- The recommender has other aims than setting work free: it puts kinds of work first. Its
  past order is rebuilt without drafts, checks, threads and conflicts, which are not
  recorded, and with the repository's test policy.

## Should the recommender count stacked pull requests?

**Worth landing alone, as a small correction, not because it was shown to help.** A pull
request stacked on another cannot merge before it, but `DependentItems` counts only the
`depends_on` of plan items.

- **Today:** 58 of the 87 open pull requests are stacked on another open one, and no plan
  item names 22 of those. Counting them changes what waits on 11 of the 50 listed ones. For
  example, #494 goes from 4 to 37 and moves from place 2 to 1. The five of its stack that
  stand on places 14 to 30 (#490, #492, #491, #493, #495) move to 8 to 13, and #299 from 50
  to 14.
- The top hardly moves: eight of the first ten stay in it, because the kind of work and the
  effort are ranked before what waits.
- **On past days:** it sets free the same number of steps on all 17 test days. On the 21
  days before, more on 5 and fewer on none, but only one more different step. The stacks of
  pull requests that have merged since are not known, so past days show too little of it.

## What it does not do

- It is based on nine weeks, so there are only a few separate 14-day windows. Days next to
  each other share most of their data.
- The size of a pull request on a past day is not recorded. Its final size stands in, for
  every order alike.
- A merged pull request's earlier base branch is not known, so past stacks come only from
  the plans' `depends_on` and from those still open.
- Dates that had already fallen due are the near ones. Dates further away could not be
  checked.
- Goals are not on `main`, so a goal is given as the names of its plans or items.
- Items of other repositories are left out.

## Recommendation

1. **Drop `basstler plan forecast`** and the simulation, and do not put target dates on it.
   Issue 448 can still show target dates, but not a computed "on track".
2. **Land the stack count** in the recommender's `DependentItems`, as one small pull request.
3. **Keep the recommender's order.** Try the simple list beside it, not in its place:
   `basstler plan review-next` as the open pull requests that anything waits on, the smallest
   first, no simulation. That is one small pull request too.
4. **Prove or drop that list on new days.** Four weeks after it lands, compare it with the
   recommender again, on days no one has looked at, and by what really landed. If it does not
   win there, remove it.

## Files

- `HYPOTHESIS.md`: the success numbers, committed first, with dated notes at the end.
- `data/`: the 453 pull requests as read on 23 December, and the day each was first reviewed.
  The plans are read from the public branch `claude/personal-notes` at the commit named in
  `measure.py`.
- `measure.py` writes one row for every forecast and walk into `results/`; `judge.py` computes
  the numbers above from them (`results/numbers.txt`). `recommender_order.py` rebuilds the
  recommender's order of a past day. `open_pull_requests.py` computes how open pull requests
  stopped merging and what counting stacks changes (`results/open_pull_requests.txt`).
  `make_page.py` writes the page.
