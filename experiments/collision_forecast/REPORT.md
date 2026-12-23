# Collision forecast: refuted

**On the newest 44 pull requests the forecast left 97 % of the conflicts it was meant to
prevent. The target was at most 50 %. I recommend dropping it.**

*Corrected on 2026-12-23 after a review. The verdict stands. What changed: what the 411
collisions are, why the forecast fails, and the two smaller ideas.*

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

`basstler plan start-set` reads the plans and branches as last fetched and takes 10 to 18
seconds on a busy machine. `--running` takes a pull request's number or `<plan>/<item>`.
Real output, shortened:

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
hold back 102 items. The command knows only work a plan records: 51 of the 112 pull requests
open on 2026-12-23, and 39 of the 100 newest.

Small faults, left as they are: a pull request no plan records ends in a traceback, and the
command does not say how old the plans it reads are.

## How it was measured

- Of 450 pull requests, 147 had an item written before they started. The oldest 103 set the
  forecast up. The newest 44 tested it, once.
- Every forecast read only commits older than the work it forecast.
- A *pair* is two pull requests open at the same time, neither built on the other. The test
  has 952 pairs; for 3 of them a rewritten branch leaves the text conflict unknown.
- A pair *collided* when git reports a conflict in some file and both pull requests changed a
  file **of that name**: 411 of 949 pairs (43 %). This is narrower than the count registered
  first, and looser than it should be; see "Other ways to count".
- *Precision*: the share of warnings that were right. *Recall*: the share of collisions
  warned of.
- *Five workers*: at each start, a method picks up to five of the ten newest open pull
  requests. *Work kept* and *collisions left* compare its picks with taking the newest five.
- *One at a time*: each start meets the four newest open pull requests, and a method lets it
  go or makes it wait.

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
| Random warnings, as many as the forecast (average of 20 draws) | about 67 | - | - | 100 % | 105 % | - |
| **Forecast** | 67 | 63 % | 10 % | 100 % | 97 % | 98 % |
| Forecast, plus what running branches changed | 0 | - | 0 % | 100 % | 100 % | 100 % |

The *stricter count* keeps only conflicts that no third pull request explains: 73 of the 411.
A rule can leave more than 100 % because it swaps in other pull requests, which may collide
more.

**One at a time**, the forecast let 29 of the 44 starts go (66 %), and those still had 32 of
the 40 collisions (80 %).

**Other ways to count.** Git cannot merge the two heads of 795 of the 952 pairs (84 %). That
is the count registered first, but it includes conflicts a third pull request brought in. The
411 leave those out only roughly, because the script compares file names and not whole paths:
138 of them share no changed file, and 60 still share none when renames are followed. The
outcome is the same under every count:

| What counts as a collision | Pairs | Collisions the forecast leaves, five workers |
|---|---|---|
| Git cannot merge the two heads (registered first) | 795 | 111 % (182 against 164) |
| Conflict, and both changed a file of that name (used above) | 411 | 97 % (107 of 110) |
| The same, and the two share a changed file, renames followed | 351 | 92 % (81 of 88) |
| Both changed the very file that conflicts | 230 | 92 % (78 of 85) |
| No third pull request explains it (stricter count) | 73 | 98 % (43 of 44) |
| Both changed one function, method or class | 207 | 82 % (59 of 72) |

The first and third rows were counted on the test's own pairs only. A pool can also hold two
older pull requests; collisions between those are missing there.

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
- **The warning limit did not carry over.** Chosen on the older pull requests, it warned of
  30 % of their pairs but only 7 % of the test pairs. The variant with branches warned of
  nothing for the same reason. Correcting it does not help: warning of 30 % of the test pairs
  leaves 83 to 127 %, depending on the count.
- **Keeping apart all work that shares a file costs too much.** Knowing exactly which files
  each pull request changes would leave none of the 85 collisions in which both changed the
  conflicting file. But it would keep only 78 % of the work, and the target was 80 %. (The
  first version said 47 % would be left; that came from comparing file names.)

## What this does not show

- The test is 44 pull requests of one repository. The stricter five-worker column rests on
  44 collisions, so its 45 % for the same-plan rule may be luck: the same count gives 83 % on
  the older pull requests, and the main count gives 103 % on the newest.
- 303 pull requests had no item beforehand and could not be tested.
- Conflicts were counted, not the time spent resolving them.

## Recommendation: drop it

Do not land the forecast or `basstler plan start-set`. No pull request should come from the
forecast itself. Of the two smaller ideas, only the second may be worth a pull request:

1. **Items declare the files they will change.** Not as a rule that makes work wait: one at a
   time, with the files known perfectly, only 4 of the 44 starts could have begun.
2. **When work starts, list the open branches that already changed the same files.** As
   information only. If the new work's files are known exactly, this catches 77 % of the
   collisions by the stricter count, but only 16 % of what it lists is one. Try
   `check_scope_overlap.py` first: it does this lookup today for `/add-plan-item`.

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

The review's numbers come from its own scripts, which are not kept here: every row of "Other
ways to count" except the 411, the 73 and the shared definitions, the 138 and the 60, the
limit's 30 % and 7 % with its correction, the 85, and the 77 % and 16 %.
