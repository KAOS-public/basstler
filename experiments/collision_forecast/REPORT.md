# Collision forecast: refuted

**On the newest 44 pull requests the forecast left 97 % of the conflicts it was meant to
prevent. The target was at most 50 %. I recommend dropping it.**

## The problem

Several sessions work on this repository at once. A *claim* stops two of them from taking
the same plan item. Nothing stops them from taking two different items that change the same
code, and that shows only when the second pull request conflicts.

## The idea

Before work starts, forecast which files it will change, and start only items whose files
probably do not overlap. The forecast reads what is written beforehand: the item's text,
its plan, the files earlier similar items changed, and which files change together in git.
It is a fixed calculation and calls no model.

## Try it

`basstler plan start-set` reads the plans and branches as last fetched and takes about 8
seconds. `--running` takes a pull request's number or `<plan>/<item>`. Real output,
shortened:

```console
$ basstler plan start-set --running 382 --running review-triage/keyword-argument-triage --count 5
Start side by side (5):
  authoring-profile/no-static-methods-rule
  basstler-reliability/action-exchange-models
  basstler-setup-ux/one-call-labels
  basstler-setup-ux/one-token-command
  change-evidence/evidence-cost
Wait, because they probably collide (110):
  bash-to-python/program-calls: risk 0.98 with goal-paths-split/port-to-main, both likely in packages/hub/src/basstler/plan_site/locations.py, test_support/basstler_testing/constants/paths.py, plugin/hooks/session-start.sh
  ...
Could start too, but enough was chosen (10).
```

*Risk* only ranks pairs; 0.98 does not mean a 98 % chance. Here two running pull requests
hold back 102 items. The command also knows only work a plan records: 28 of the 100 newest
open pull requests. Any other number ends in an error.

## How it was measured

- Of 450 pull requests, 147 had an item written before they started. The oldest 103 set the
  forecast up. The newest 44 tested it, once.
- Every forecast read only commits older than the work it forecast.
- A *pair* is two pull requests open at the same time, neither built on the other. The test
  has 949 pairs. Git could not merge 411 of them (43 %): those *collided*.
- *Precision*: the share of warnings that were right. *Recall*: the share of collisions
  warned of.
- *Five workers*: at each start, a method picks up to five of the ten newest open pull
  requests. *Work kept* and *collisions left* compare its picks with taking the newest five.

## Result against the numbers committed first

| | Wanted | Reached | |
|---|---|---|---|
| 1. Five workers: work kept / collisions left | at least 80 % / at most 50 % | 100 % / **97 %** | fails |
| 2. Recall | at least 60 % | **10 %** | fails |
| 3. Precision | at least 40 %, above every simple rule | 63 %, but "same package" has 73 % | fails |
| 4. No simple rule does as well on 1 | none | none | holds, but means little when 1 fails |
| 5. Trial: collided work, against claims alone | at most half, nothing done twice | 0 to 78 % of it, nothing done twice | only when items name most of their files |

`HYPOTHESIS.md` says that failing number 1 refutes the idea.

| Method | Warnings | Precision | Recall | Work kept | Collisions left | Left, stricter count |
|---|---|---|---|---|---|---|
| Allow everything | 0 | - | 0 % | 100 % | 100 % | 100 % |
| Never two items of one plan | 56 | 59 % | 8 % | 100 % | 103 % | 45 % |
| Never two items naming one package | 11 | 73 % | 2 % | 100 % | 100 % | 107 % |
| **Forecast** | 67 | 63 % | 10 % | 100 % | 97 % | 98 % |
| Forecast, plus what running branches changed | 0 | - | 0 % | 100 % | 100 % | 100 % |

The *stricter count* keeps only conflicts that no third pull request explains: 73 of the 411.
A rule can leave more than 100 % because it swaps in other pull requests, which may collide
more. The branch variant warned of nothing because its limit, chosen on the older pull
requests, did not carry over.

**The trial.** Five workers took 5 made-up plans of 30 items each, with real merges. Totals:

| Items name | Claims alone: collided / rounds | Claims and forecast: collided / rounds |
|---|---|---|
| all their files | 83 / 117 | 0 / 241 |
| 60 % of them | 83 / 117 | 23 / 192 |
| 20 % of them | 83 / 117 | 65 / 122 |

Without claims, 90 pieces of work were done twice; with claims, none. A *round* is one turn
of all workers, so avoiding every collision took twice as long.

## Why it fails

- **The descriptions do not say enough.** They clearly name 2 % of the existing files the
  work goes on to change, and 44 % of the changed files do not exist yet. Of the ten files
  the forecast ranks highest, 22 % were changed.
- **Most conflicts are not about the choice of items.** 391 of the 411 involve a pull request
  open for more than two weeks. Even perfect knowledge of the files each one changes would
  leave 47 % of the collisions with five workers. By the stricter count it would leave none.

## What this does not show

- The test is 44 pull requests of one repository. The stricter five-worker column rests on
  44 collisions, so its 45 % for the same-plan rule may be luck: the same count gives 83 % on
  the older pull requests, and the main count gives 103 % on the newest.
- 303 pull requests had no item beforehand and could not be tested.
- Conflicts were counted, not the time spent resolving them.

## Recommendation: drop it

Do not land the forecast or `basstler plan start-set`. No pull request should come from the
forecast itself. Two smaller ideas are worth a pull request each. Neither has been tested on
real work:

1. **Let an item declare the files it will change**, and compare declarations when work
   starts. The trial suggests this helps only if most files are declared.
2. **When work starts, list the open branches that already changed those files.** It is a
   lookup: `check_scope_overlap.py` does it today for `/add-plan-item`.

Closing or merging long-open pull requests sooner may do more than either, since 95 % of the
conflicts involve one. That is a link in the data, not a proven cause.

## Recompute the numbers

Run from the repository's root, in a clone with the full history of `main` and
`claude/personal-notes`. Results are in `data/`.

| Command, after `python -m experiments.collision_forecast.` | Writes |
|---|---|
| `record_history .` (also needs each pull request's head as `refs/experiment/pull/<number>`) | `history.json` |
| `measure . tune` | `settings.json` |
| `measure . check` (the older pull requests) | prints only |
| `measure . test` | `results.json` |
| `explain .` | `findings.json` |
| `trial` | `trial.json` |
