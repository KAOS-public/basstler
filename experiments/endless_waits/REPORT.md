# Endless waits: what holds basstler's plans up, and what to do about it

Measured 2026-12-23, 10:03 UTC, on the plans of `KAOS-public/basstler`. Branch
`experiment/endless-waits`; it never merges. This is the second version: a review found
two pieces of the first one's advice wrong ([what changed](#what-the-first-version-got-wrong)).

## The problem

An **item** is one planned pull request. basstler's plans hold 435 open items, and 292 of
them wait on another item that has not landed. Nobody could see which waits end by
themselves and which wait on something nobody works on.

## The idea

Follow every wait to its **end**: the last thing in the chain, which itself waits on
nothing. Name its state, print a way out, and show two numbers for it. **Frees now** is how
many items have nothing left to wait for once it lands. **Holds** is how many wait on it at
all, most of them on something else too.

## Try it

```bash
basstler recommender waits --repository KAOS-public/basstler --limit 15 --data waits.json
```

It takes about a minute and changes nothing. A page of the same reading is
[`waits.html`](waits.html); it is a picture for this report, not something to land.

## What it shows

The 292 waits end in 60 things.

| The end is | Ends | Items it holds | Way out |
|---|---|---|---|
| not started, though nothing holds it | 45 | 178 | start it, once your limit allows |
| stalled: quiet for a week, 6 of them conflicting | 7 | 68 | resolve it |
| being built (#486) | 1 | 121 | none needed |
| waiting for your review (#396, conflicting) | 1 | 13 | resolve the conflicts, then review |
| waiting for an answer from you | 2 | 15 | answer |
| in another repository, missing, or deferred | 4 | 5 | see the page |

- **Your own policy is why little starts.** It allows 3 pull requests waiting for review
  while new work starts; 22 wait. The command says so first and advises starting nothing.
- **Landing one thing frees little.** #486 holds 121 items but frees 3. The end that frees
  the most is `basstler-docs/documentation-rules`: 6. `plan-graph/graph-model` holds 33 and
  frees 1; `change-evidence/test-markers` holds 28 and frees 2. 26 of the 60 ends free
  nothing alone.
- **9 waiting items could be begun** on a branch that has not landed, once the limit
  allows, but all of those branches conflict with `main`. An hour earlier it was 11, two on
  the clean branch of #486, which has since been taken up again.
- **10 of the 45 not-started ends come with a warning** in their plan entry, such as an
  overlap or an owner's decision. The command quotes it.

## Results against the numbers committed first

[`HYPOTHESIS.md`](HYPOTHESIS.md) was committed before anything was measured; every changed
definition is a dated note at its end.

| | Claim | Needed | Measured | |
|---|---|---|---|---|
| H1 | held items with an end nobody works on | 20% | **80%** | confirmed, but it mostly measures a backlog |
| H2 | held items that the 5 largest ends hold | 50% | **53%** | confirmed, barely |
| H3 | declared dependencies the later pull request did not use | 30% | **4%** of 48 pairs; 9% of 55 with those the plans dropped | **refuted** |
| H4 | errors of that check in 20 pairs read by hand | at most 4 | **3** | confirmed |
| H5 | undeclared pairs are "used" less often than declared ones | 20 points | **72 points**; 61 against pairs that merged close together | confirmed |
| H6 | the plan's text predicts unneeded dependencies | precision 70% | 2 guesses, 0 or 1 right | **not enough data** |
| H7 | waits on unstarted items last longer | 2 times | half are over after **4.5 days** if a pull request was open; for unstarted items, half **never** ended | confirmed |

- **H1** counts work that is only next in the plan. Items waiting on something that was
  begun or planned and then *stopped* are **24%** (69 of 292), still above 20%.
- **H3**: in 38 of 48 pairs the later change names, edits or rewrites something the earlier
  one wrote; 8 only touch a common file; 2 share nothing. That is a sign of use, not proof
  of need: by hand, 3 of 20 were not needed. Eight more dependencies (seven pairs) were
  dropped from the plans before they merged; 3 of those seven share nothing.
- **H7** counts waits that still last: of 689 on an unstarted item, 88 ended.

## What the first version got wrong

- It read conflicts from a stale label. Merged by git, #486 is clean, while #245, #315,
  #347, #349, #382 and #396 conflict.
- "29 items could start today": 17 had an open pull request already and one waited on a
  decision.
- It ranked by *holds*, never showed *frees now*, and advised starting more despite your
  review limit.

## What it does not do

- Whether a draft waits for your review is a guess: its checks passed, or it is quiet with
  nothing to fix. basstler keeps every pull request a draft until you reviewed it.
- The warnings are found by a list of words chosen while reading these same 45 notes, and
  still miss at least 2 of the 12 I count: read the note.
- It counts items, not their value. The numbers move by the hour, as #486 shows.
- "Used" cannot see behaviour relied on without naming it, 48 pairs is few, and one session
  did the hand reading.
- Items of other repositories are counted and not named.

## Recommendation: split and land the command, drop the rest

1. `DependentItems` keeps what each entry names, also when that is no item, and a whole
   plan's deferred items no longer count (`Plan.is_effectively_done`).
2. "Frees now" beside "committed items waiting on it" on the hub's task cards. The ranking
   still goes by the second number; ranking by the first is your decision, not made here.
3. The kinds of ends, with conflicts found by the existing merge probe.
4. `basstler recommender waits`, with your review limit and the plan's warnings.

One question before the hub shows more: an item held only by deferred or closed work is
listed nowhere on it, and a test says so on purpose for deferred work. Should it be?

Dropped: the check whether a dependency was used, and the page. They stay beside this
report to recompute its numbers; the check's tests are in this branch's history at
`e72ca1692`.

**Without any code**, today: let #486 finish, resolve #315 and #347 (each frees 2, and
neither is new work), then #245, #382, #371 and #349 (each frees 1).

## The data

`decide.py` prints the numbers above from `data/`. `measure_ends.py` writes the ends from
GitHub as it stands; the other `measure_*.py` scripts need a full clone with the branch
`claude/personal-notes`, read at `61c6d349`. `data/sample_verdicts.json` holds the 20 pairs
read by hand, each with its reason.
