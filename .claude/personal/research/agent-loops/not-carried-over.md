# What plan-run did not carry over

The plans agentic-loops and loop-review-quality joined plan-run on 2026-12-26, when the automatic loop (#315) was closed. This lists what fell away or got thinner, with why. Both plans stand whole at notes commit [eee25bcc3](https://github.com/KAOS-public/basstler/tree/eee25bcc32d6aec47a08c927aeb46677abe6fb0a/.claude/personal/plans), under `agentic-loops/` and `loop-review-quality/`.

## The automatic loop's code

- **A session that starts the next one by hook (#315)**: an orchestrator starts them now. The code, refreshed, is on branch `experiment/refresh-315` (f06050e56).
- **The lesson of its last commit**: "Never count a review that failed as one that found nothing". It holds for the judge too: a missing verdict is not checked, never done.
- **Marking every pushed pull request viewed at turn end**: noted in review-triage/mark-viewed-own-pull-requests.

## Ideas that fell away

- **Loop contract** (goal, checks, intent, budgets, autonomy and merge policy, set by the user, with no defaults, so no run starts without answers): the reserved list, the run's mode and plan-run/run-limits hold what only the owner decides.
- **How often to audit finished work**: it was part of the contract. plan-run/run-metrics only shows which kinds of item can be sampled.
- **Suggested answers read from the repository** (its test and lint commands, protected paths, dependency files): served the contract only. Worth taking up if protected-changes must fit other repositories.
- **A guided set-up of every checkpoint**: served the contract only; the owner tells the orchestrator.
- **Its rule of thumb**: automate checks, escalate judgement and risky steps, leave done, checks and acceptance to the user. No item needs it, but it still describes the split.
- **A model setting for the review**: the item's difficulty gives the judge's model.
- **A whole item loop as one workflow**: a second kind of automatic loop. On branch `experiment/found-work-single` a loop cost 519,000 tokens for each new change two quick readers would merge, a single agent 134,000.
- **Loop stages in GitHub Actions**: orchestrators already run with the computer off, and it rests on GitHub's scheduler.

## Ideas that got thinner

- **Block an edit to a check as it happens**: plan-run/protected-changes finds it from the diff instead, which shows every change.
- **Stop changes outside an item's files**: waited for the contract; no item does it now.
- **Check, before a stage ends, that the next session can start**: the orchestrator retries a child twice, then reports the command that continues it.
- **Started and ended comments on the pull request**: the session list shows both.
- **Count the open review threads at the reviewed commit**: plan-run/stop-rule reads the verdict post instead.
- **Turn limit, permission mode, allowed tools and a log per session**: flags of sessions started locally by the hook; only the budget stayed.
- **A run on a local computer, and the cost of each stage**: plan-run/trial asks for no local run and records tokens per item.
- **One finder for each changed file, then a ranking**: the judge reads the whole change and tries to refute each finding.
- **A test that code accepted in round 1 gets no new finding in round 2**: the judge skill only says what round 2 reads.
- **Waiting for design findings and invariants before a whole plan runs**: plan-run/stop-rule counts both as blocking once their items land; nothing waits for them.
- **Recording a point the judge moved in the other item's notes**: the verdict post names that item.

## Standing rules left out

- **A started session never waits for an answer, and only the user restarts a stopped loop**: replaced by open points and one batch of questions.
- **Record it when Claude Code has no hook for a guard**: guards may now be computed from the diff.
- **A new kind of loop is proposed on the tracking issue first**: every structural change of a plan already is.
- **No round that cannot add anything**: now the no-progress check and the two-round limit in plan-run/stop-rule.
- **No loop merges or releases**: still the owner's, unless the orchestration mode gives merging to the orchestrator.
- **Order loop-review-quality by what the first real run shows**: that plan is gone; its kept ideas are part of the judge.
- **Tests first, on recorded data, never live**: AGENTS.md asks for tests first; "never live" stands only in the item notes that name mocked GitHub or samples.
- **Commit trailer, sign-off and release label** (from plan-run's own rules): AGENTS.md and CONTRIBUTING.md say them.
