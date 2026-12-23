# A plan in a day: hypothesis

Written on 2026-12-23, before anything was built. Never edited afterwards; notes are added at the end, with their date.

## The problem

A plan is a list of pieces of work, its *items*, each meant to become one pull request. Items go one by one: build, wait
for a review, merge, start the next. A plan stays open for weeks although most of its items are small. The owner allows
whole plans to be built without them as an experiment, and to be reviewed part by part only once they are satisfied.
Nobody has shown what that yields or costs.

## The idea

Carry one whole plan, `core-robustness` (twelve items that were not started, all tidying of the plan and payload models),
from start to end in one run on one *integration branch*: a branch every finished item is merged into and that is kept
*green*, meaning its tests pass.

The loop, for each round of three or four items that can be built beside each other:

1. build each item on a branch of its own, started from `main`, test first;
2. run the tests it can affect there, so on `main` plus that item alone;
3. have a fresh judge, who did not build it, decide from the difference and the item's text alone whether it is fit;
4. fix what the judge found, at most twice, then set the item aside with the reason;
5. merge it into the integration branch, one merge commit per item, and run the affected tests on the merged tree; if they
   turn red, find the item that did it and take it out.

## The twelve items

| Item | What it asks for | Known before starting |
|---|---|---|
| `file-key-models` | the keys of workflow, pyproject, hub, board and exchange files are spelled only in the models reading them | five separate files; estimated large |
| `report-key-models` | command reports are dataclasses, not dictionaries keyed by an enum | estimated large |
| `pull-request-record-model` | a pull request read from GitHub is a validated model, not a dictionary | about 40 files name it; estimated large |
| `workflow-template-values` | the values each workflow template takes are a dataclass | |
| `hub-registry-rename` | `registry` becomes `hub_registry`, in the code, in the hub file and in the command options | changes a stored format and an option |
| `has-repository-meaning` | say what `HasRepository` means and check each of its subclasses against it | |
| `has-remote-root` | the field `remote_root` is declared once | |
| `shared-field-mixins` | titles, page addresses and a written repository are declared once each | |
| `item-holds-plan` | an item holds the plan it belongs to | never beside `frozen-item` |
| `frozen-item` | an item holds only what its plan file says and cannot change; what GitHub says is held elsewhere | never beside `item-holds-plan` or `pull-request-record-model` |
| `review-author-account` | the author of a review is the existing account class | renames a public name |
| `review-timestamps-datetime` | times of reviews and comments are read as times, not text | |

This run changes no stored format, hook, permission or default. `hub-registry-rename` asks for one, so at most its other
part can be built here, and it can then only count as *partly done*. Renames of public names are done and listed, because
the owner has to agree to them before they land.

## What is counted, and what counts as success

*Finished* means: everything the item's text asks for is done, a fresh judge called it fit, it is merged, and its affected
tests pass on the integration branch. An item done in part is reported as *partly done* and never counted as finished.
*Separable* means: the item's branch, started from `main` and holding nothing of the other items, passes its affected
tests, so it can become a pull request of its own.
*Affected tests* are those of every package that holds a changed file or a direct or indirect user of one that changed.
*Hand-written lines* are lines added plus lines removed by the item's branch, tests included, generated files
(`AGENTS.md`, `uv.lock`, `plugin/hooks/hooks.json`) left out.

| Measure | Success | Refutes the hypothesis |
|---|---|---|
| Items finished | at least 9 of 12 | fewer than 6 |
| Longest time the integration branch is red | one item | two or more items merged on top of a red one |
| Items separable | at least 8 | fewer than two thirds of the finished ones |
| Finished items of at most 400 hand-written lines | at least 7 | fewer than half of the finished ones |
| Items the judge called fit at the first reading | at least half | fewer than a quarter |
| Items set aside after two fixing rounds | at most 3 | more than 5 |
| From this commit to the last merge | at most 24 hours | |
| Whole test suite on the final tree | passes | fails because of an item |

The hypothesis holds if every success number is met, is refuted if any number in the last column is reached, and is
otherwise only partly supported, with the missed numbers named.

Recorded without a target: time per item from start to merge, fixing rounds, what the judges found, conflicts between
items when merging, and the number of agents the run took.

## What this run cannot show

- Whether the owner agrees with the result. A judge is a language model like the builder and may share its blind spots.
- What another plan would yield. These items change no behaviour on purpose, so the existing tests catch most mistakes; a
  plan of new features has no such net.
- A fair price. One builder and separate judges shared a computer of four cores with six other experiments, so times are
  longer than they would be alone.

## Notes added later

- 2026-12-23, before the first item was merged: the per-item test command leaves out
  `hooks`, `plan` and `setup` under `packages/basstler/tests`. They run on every change
  because they read the repository through git, and took over 30 minutes for one item on
  this shared machine. They run once per round on the merged tree instead, and in the whole
  suite at the end. So "integration branch red" is measured per item without them and per
  round with them.
- 2026-12-23: the tests run without `CLAUDE_CODE_REMOTE`, which this machine sets and CI
  does not. With it, one test of `packages/notes` fails on main too.
