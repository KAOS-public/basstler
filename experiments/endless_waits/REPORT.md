# Endless waits: what holds basstler's plans up, and what to do about it

Measured 2026-12-23 on the plans of `KAOS-public/basstler`. Branch
`experiment/endless-waits`; it never merges.

## The problem

basstler plans hold 435 open **items** (an item is one planned pull request). 292 of them
wait on another item that has not landed. Nobody could see which waits end by themselves
and which wait on something nobody works on.

## The idea

Follow every wait to its **end**: the last thing in the chain, which itself waits on
nothing. Name the state it is in, rank the ends by how many items they hold, and print one
way out for each.

## Try it

```bash
basstler plan waits --repository KAOS-public/basstler --page waits.html --data waits.json
```

Without `--repository` it reads the clone it runs in. It takes about 40 seconds and changes
nothing. The page as read today is [`waits.html`](waits.html).

## What it shows

All 292 waits end in **60 things**. No circle was found, and only one end does not exist.

| End is... | Ends | Items it holds | Way out |
|---|---|---|---|
| not started, though nothing holds it | 45 | 178 | start it |
| waiting for your review | 7 | 167 | review it, or build on its branch |
| waiting for an answer from you | 2 | 15 | answer |
| stalled, deferred, missing, or in another repository | 6 | 9 | see the page |

An item with several ends counts at each. Pull request #486 alone holds 121 items, 49 of
them held by nothing else, and it conflicts with its base. Two more facts:

- **29 held items could start today** on a branch that only waits for your review. Of the
  48 past pairs measured below, the later pull request was opened before the earlier one
  merged in only 5.
- Of the time that finished waits took, 70% passed **before anyone opened the pull
  request** waited on, 24% while it was built, and 6% after its last commit.

So "the cycle that never ends" is mostly work nobody was told to start, plus one review.

## Results against the numbers committed first

[`HYPOTHESIS.md`](HYPOTHESIS.md) was committed before anything was measured.

| | Claim | Needed | Measured | |
|---|---|---|---|---|
| H1 | held items with an end nobody works on | 20% | **63%** (80% by the first definition) | confirmed |
| H2 | held items that the top 5 ends hold | 50% | **53%** | confirmed, barely |
| H3 | declared dependencies the later pull request did not use | 30% | **4%** (2 of 48); 21% by the looser count | **refuted** |
| H4 | errors of that check in 20 pairs read by hand | at most 4 | **3** (looser count: 1) | confirmed |
| H5 | random pairs are "used" less often than declared ones | 20 points | **72 points** (24% against 96%) | confirmed |
| H6 | the plan's text predicts unneeded dependencies | precision 70% | **0%**; 50% by the looser count | **refuted** |
| H7 | waits on unstarted items last longer | 2 times | **6.1 days against 0.1** | confirmed |

**The dependencies are real.** The hope that many could be cut is wrong: of the 48 pairs
of merged pull requests, 38 clearly build on each other, 8 only touch the same files and 2
have nothing in common. By hand, 3 of 20 were not needed. The command therefore never
suggests that a dependency is unnecessary, except one on something deferred or missing.

**What the check counts as use:** the later change names a class, function, constant or
module the earlier one added; edits a definition the earlier one wrote; or rewrites one of
its lines. The looser count calls a pair unused when none of these holds; the strict one,
which decides H3, only when the two do not even touch a common file. **What it cannot see:** behaviour relied on without naming it. That was its one
serious error: #208 runs the Windows setup, which fails without #73, and no line says so.

## What it does not do

- "Not used" and "could have started earlier" differ. Nothing here measures the second.
- 48 pairs is few, and 722 of the 902 declared dependencies belong to items without a pull
  request yet. The hand reading was done once, by the session that wrote the check.
- H7 counts waits that ended. Of 689 waits on an unstarted item only 88 ended; 412 still
  last and 189 were dropped from the plan. Waits that take long are missing from "6.1 days".
- H2 changes whenever #486 lands.
- Whether a draft waits for your review is a guess: its checks pass, or it has been quiet
  for 7 days without failing checks or a conflict. basstler keeps every pull request a
  draft until you reviewed it, so GitHub does not say.
- It counts items, not their value: an end holding 30 unwanted items ranks high.
- Items of other repositories are counted and not named. Titles naming one are withheld.

## Recommendation: split and land the command; drop the dependency check

1. Every plan read together: `PlanDirectory.every_plan`, `Plan.is_effectively_done`.
2. The ends of the waits: `WaitGraph`, `WorkActivity`, `WaitEnd`.
3. `basstler plan waits`, as text and JSON.
4. The page, preferably as a panel of the plan site instead of a file.
5. A session start line naming the largest end you alone can move, and the largest one a
   session could start. Not built here.

Dropped: `dependency_use.py`, `python_definitions.py` and their tests; they answered the
question and nothing needs them again.

What helps today without any code: review #486, tell sessions to start the 29 items on
branches awaiting review, and start `plan-graph/graph-model` (33 items) and
`change-evidence/test-markers` (28).

## The data

`data/` holds what was measured; `decide.py` prints every number of the results table from
it. The `measure_*.py` scripts write it: `measure_ends.py` from GitHub as it stands, the
others from a full clone with the branch `claude/personal-notes`, read at `61c6d349`.
`data/sample_verdicts.json` holds the 20 pairs read by hand, each with its reason.
