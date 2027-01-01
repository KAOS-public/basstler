# Deciding how an item gets worked: auto mode, plan mode, or asking

## The three modes

- **`plan`** — present the plan via `ExitPlanMode` and stop until the user
  approves it. Nothing is created before then.
- **`auto`** — draft the same plan, record it, and implement it without
  asking. The user reviews the finished draft pull request. **The default.**
- **`ask`** — put the choice between the other two to the user.

## Resolving which one is in force

Run this after gathering the item's context, which an `ask` question needs:

```bash
"${BASSTLER_PLUGIN_ROOT}/hooks/basstler.sh" plan.item_mode resolve --skill <kickoff|resolve>
```

It prints one JSON object: `mode`, `source` (`invocation_argument` |
`personal_setting` | `committed_default`, the first that applies), and the
`setting_key` and `personal_setting_path` behind it. Pass `--requested <mode>`
when the user named a mode in the invocation itself.

If it exits 6 (`pinned_modes_unreadable`), the personal notes cannot be reached.
Tell the user so, ask with `AskUserQuestion` whether to start straight away
(`auto`) or show a plan first (`plan`), and go on by running it again with
`--requested <answer>`.

Never infer the mode from anything else, such as how the request was phrased.

To pin a mode for one skill, or for both as here:

```bash
"${BASSTLER_PLUGIN_ROOT}/hooks/basstler.sh" plan.item_mode set --skill kickoff --skill resolve --mode <mode>
```

This writes the personal-notes branch, so run it only when the user's answer
carries a standing preference: "always", "from now on", "stop asking me".

## When the mode is `ask`

Put it with `AskUserQuestion`, one question, two options in this order:

- **Implement now** — "Go straight to the implementation and leave you a draft
  PR to review."
- **Plan first** — "Draft a plan and stop for your approval."

State a recommendation and *why*, drawn from the material already gathered:
whether the item's `notes` and `roadmap.md` section settle the design calls,
every dependency came back ready, a sibling PR established the pattern to
follow, and anything is still open. What that material answers is not open.

## What `auto` mode still obliges

- **Write the plan down before implementing it** — the roadmap section and the
  PR-progress note, as for an approved plan.
- **Keep the pull request a draft**, and keep its description matching what the
  work actually does as it changes.
- **Record decisions as you make them**, in the PR-progress note and the
  description.
- **Judge the scope anyway**, once the plan is settled, as no approval prompts
  it here: does the work span more than one pull request or session, and so need
  plan items of its own?

## When `auto` mode still stops and asks

Stop and ask via `AskUserQuestion` when a decision:

- changes the item's scope or contract as recorded in `plan.yaml` or
  `roadmap.md`;
- is not easily revertible; or
- departs from the settled plan in a way the item's own description would not
  lead a reviewer to expect.

Anything below that bar is yours to decide: decide it, record it, and carry on.
