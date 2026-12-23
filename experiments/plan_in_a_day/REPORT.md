# Plan in a day: interim report

State of 2026-12-23, 12:20 UTC. Ten items are built, none is judged or merged yet. This file is
replaced when the round ends.

## The problem

The plan `core-robustness` lists twelve cleanups of basstler's own code. Done one pull request at a
time, each waits for a person before the next can start.

## The idea

Build every item on a branch of its own, let a reader who sees only the diff and the item's text (a
*judge*) decide whether it does what the item asks, and merge the fit ones into one *integration
branch*, one merge commit per item. An item is *separable* when its tests pass with that item alone
on main, so that it can still land by itself. The loop is the command
`python -m basstler.plan.plan_run`; its state is `run.json` beside this file.

## Items

See an item's diff with `git diff 30a3c5dad origin/experiment/plan-in-a-day-<item>`. Lines are added
plus removed, without generated files. "Tests alone" are the tests the change affects, run with that
item alone on main `30a3c5dad`, without three slow test folders of `packages/basstler` (hooks, plan,
setup), which have not run on any item's complete change yet.

| Item | Lines | Tests alone | Judge | Needs your yes |
|---|---|---|---|---|
| has-remote-root | 127 | pass | waiting | three site classes became frozen |
| workflow-template-values | 266 | pass | waiting | public names removed |
| review-author-account | 95 | pass | waiting | public class `Author` removed |
| has-repository-meaning | 326 | pass | waiting | three fields renamed, one new rule in AGENTS.md |
| review-timestamps-datetime | 121 | pass | waiting | field types change from text to a time |
| shared-field-mixins | 312 | pass | waiting | one rule reworded |
| hub-registry-rename | 812 | pass | waiting | **done in part**: the stored key and `--registry` keep their names |
| file-key-models | 1095 | pass | waiting | public names removed, some renamed |
| report-key-models | 1250 | pass | waiting | public names removed; one command prints two keys in the other order |
| pull-request-record-model | 1327 | running | waiting | public names removed; answers without a state are refused |
| item-holds-plan | | not built | | |
| frozen-item | | not built | | |

## Against the numbers committed first

| Measure | Success | So far |
|---|---|---|
| Items finished | at least 9 of 12 | 0; at most 9 are possible, as one of the ten is done in part |
| Integration branch red | at most one item | nothing merged yet |
| Items separable | at least 8 | 9 pass alone, the tenth is running |
| Items of at most 400 lines | at least 7 | **missed**: 6 of the 10 built |
| Judged fit at the first reading | at least half | no verdict yet |
| Set aside after two fixing rounds | at most 3 | no verdict yet |
| Hypothesis to last merge | at most 24 hours | first round built after 3.5 hours |
| Whole suite on the final tree | passes | not run |

## What it does not show yet

- Whether the items are right: only their tests and their builder say so.
- Whether they hold together: nine pairs of the ten change the same lines and need a merge by hand.
- Whether they still fit main, which moved on: seven of the ten conflict with `1fe7a39d6`.

## Recommendation

None before the verdicts. If the run ends here, the three items without a conflict on main
(has-remote-root, workflow-template-values, review-author-account) are the cheapest to land first.
