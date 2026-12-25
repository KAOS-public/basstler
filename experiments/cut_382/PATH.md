# Part 1: the ordered path to a plan item

Written before the command was built, from the plan files at `9177df4f9` on the notes branch
and the pull requests' states on 25 December 2026. The results are added at the end.

## What the command must show

For one item, named `<plan>/<item>`:

1. Every unfinished step before it, then the item itself, each after everything it depends on.
2. For each step, the dependencies it waits for. It waits for a dependency until that is
   done, merged or out of draft: main's own rule, not a new one.
3. For each step, the status its plan records and its pull request's state.

"Unfinished" means neither recorded as done nor merged. A finished step is left out and
counted. The walk goes on behind it, so an unfinished step there is still shown.

## What it must never do

Print a shorter path as if it were complete. So:

| Case | What must happen |
| --- | --- |
| The item asked for does not exist | an error naming it, no path |
| A circle of dependencies | an error naming the circle, no path |
| A step names an item that does not exist | the path, marked incomplete, naming the gap |
| A step's other notes cannot be read | the same, saying that they could not be read |
| A step waits for a whole plan that holds no item yet | the same, saying so |
| A step stacked on work left out of a plan handover | the same, naming that work |
| A step's pull request could not be read on GitHub | the step stays, and the path says it may be finished |

An incomplete path also ends the command with a status other than 0.

## How it is measured

- **Five real items of different depth**, worked out by hand below: one step, one plan of 4,
  8 steps over 2 plans, 11 over 6, and 20 over 7.
- **One path into another repository's notes.** No plan here names one, so no real case
  exists. A test publishes two plans on a local notes branch and reads them through git.
- **Pass:** the same steps, no more and no fewer; each after what it depends on; and for each
  step the same waits. The order may differ from the hand-made one where both are valid.
- **Each row of the table above** has a test.

By hand means: each item's own entry was read in the plan file, and its `depends_on` followed
one entry at a time, without the code that is measured.

## The paths worked out by hand

"Waits for" uses the pull request states read the same day: #396 is open and out of draft;
#245, #300 to #303, #486 to #490 and #492 are drafts. No step is finished.

### `review-model/soundness-edges`: 1 step

| Step | Waits for |
| --- | --- |
| `review-model/soundness-edges` | nothing |

### `flows-as-code/flow-tracer`: 4 steps, 1 plan

| Step | Waits for |
| --- | --- |
| `flows-as-code/experiment` | nothing |
| `flows-as-code/verdict` | nothing |
| `flows-as-code/flow-construct` | `flows-as-code/verdict` |
| `flows-as-code/flow-tracer` | `flows-as-code/flow-construct` |

### `review-triage-stack/viewed-state-start`: 8 steps, 2 plans

| Step | Waits for |
| --- | --- |
| `review-triage/move-triage` | nothing |
| `review-triage/keyword-argument-triage` | `review-triage/move-triage` |
| `review-triage/binding-renames` | `review-triage/keyword-argument-triage` |
| `review-triage/script-pull-request-url` | `review-triage/binding-renames` |
| `review-triage-stack/script-workspace-install` | `review-triage/script-pull-request-url` |
| `review-triage-stack/namespace-packages` | `review-triage-stack/script-workspace-install` |
| `review-triage-stack/member-moves` | `review-triage-stack/namespace-packages` |
| `review-triage-stack/viewed-state-start` | `review-triage-stack/member-moves` |

### `design-review/knowledge-accessibility`: 11 steps, 6 plans

| Step | Waits for |
| --- | --- |
| `design-review/design-corpus` | nothing |
| `design-review/design-measures-experiment` | `design-review/design-corpus` |
| `flows-as-code/golden-flows-experiment` | nothing |
| `design-review/explicitness-determinism-study` | `design-review/design-measures-experiment` |
| `design-review/design-review-verdict` | `design-review/design-measures-experiment`, `flows-as-code/golden-flows-experiment`, `design-review/explicitness-determinism-study` |
| `review-triage/move-triage` | nothing |
| `review-model/shared-definition-catalogue` | `review-triage/move-triage` |
| `change-evidence/test-markers` | nothing |
| `invariants/invariant-model` | `change-evidence/test-markers` |
| `invariants/competency-questions` | `invariants/invariant-model`, `review-model/shared-definition-catalogue` |
| `design-review/knowledge-accessibility` | `design-review/design-review-verdict`, `review-model/shared-definition-catalogue`, `invariants/competency-questions` |

### `knowledge-actions/recipe-mining`: 20 steps, 7 plans

| Step | Waits for |
| --- | --- |
| `review-triage/move-triage` | nothing |
| `review-triage/keyword-argument-triage` | `review-triage/move-triage` |
| `review-triage/binding-renames` | `review-triage/keyword-argument-triage` |
| `review-triage/speed-and-progress` | `review-triage/binding-renames` |
| `code-rule-fixes/action-plan-triage` | `review-triage/speed-and-progress` |
| `code-rule-fixes/symbol-rename-actions` | nothing |
| `review-model/shared-definition-catalogue` | `review-triage/move-triage` |
| `review-model/entity-changes` | `review-model/shared-definition-catalogue` |
| `plan-graph/graph-model` | nothing |
| `review-model/review-graph-model` | `review-model/entity-changes`, `plan-graph/graph-model` |
| `review-model/class-relations` | `review-model/shared-definition-catalogue`, `review-model/review-graph-model` |
| `design-review/class-change-facts` | `review-model/class-relations` |
| `knowledge-actions/terminological-action-model` | `review-model/shared-definition-catalogue`, `code-rule-fixes/symbol-rename-actions` |
| `knowledge-actions/action-replay-proof` | `knowledge-actions/terminological-action-model`, `code-rule-fixes/action-plan-triage` |
| `knowledge-actions/diff-explanation` | `knowledge-actions/action-replay-proof`, `design-review/class-change-facts` |
| `knowledge-actions/recipe-registry` | `knowledge-actions/terminological-action-model` |
| `knowledge-actions/applicable-recipes` | `knowledge-actions/recipe-registry` |
| `operator-workspaces/every-hook-event` | nothing |
| `knowledge-actions/recipe-first-guard` | `knowledge-actions/applicable-recipes`, `operator-workspaces/every-hook-event` |
| `knowledge-actions/recipe-mining` | `knowledge-actions/recipe-first-guard`, `knowledge-actions/diff-explanation` |

## Results, 25 December 2026

Measured with `basstler plan-path show` at `2b8d47af5` on `experiment/path-to-item`. The
entries of all plans above were unchanged since `9177df4f9`.

| Item | Steps by hand | Steps printed | Same steps | Same waits | Each after what it depends on |
| --- | --- | --- | --- | --- | --- |
| `review-model/soundness-edges` | 1 | 1 | yes | yes | yes |
| `flows-as-code/flow-tracer` | 4 | 4 | yes | yes | yes |
| `review-triage-stack/viewed-state-start` | 8 | 8 | yes | yes | yes |
| `design-review/knowledge-accessibility` | 11 | 11 | yes | yes | yes |
| `knowledge-actions/recipe-mining` | 20 | 20 | yes | yes | yes, in another valid order |

The path into another repository's notes passes as a test, and so does each row of the table
of what it must never do. No real plan has such a case, so those are proven on made-up plans
only.

One wording is less exact than planned: work left out of a plan handover is named, but with
the same reason as an item that no plan holds, which lists the handover as one of three
possible causes.

**Size:** 370 lines without tests, about 220 of them code, against the 200 estimated in
`PARTS.md`. The rest is docstrings the rules require, and blank lines. With tests and their
plans it is 991 lines, against 400 estimated.

### What to cut first, if it must be smaller

| Cut | Lines, about | What is lost |
| --- | --- | --- |
| 1. The three separate reasons for a missing step | 35 | It still says that steps may be missing and where, but not why |
| 2. The own exit status of an incomplete path | 8 | A script can no longer tell; a reader still can |
| 3. The own error for an unknown item | 28 | The message that says what was not found and how to name it |

All three together leave about 300 lines. Not worth cutting: work left out of a handover
(about 9 lines), because the path would then look complete when it is not.
