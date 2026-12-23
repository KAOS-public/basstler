# What do a pull request's tests prove? What an independent judge found

The judge did not build the experiment. It read the tool at `439f33d5f` and tried the listed gaps on main at
`d8c9334c3`, on 23 December 2026. (`JUDGE.md` is the builder's own rule for judging breaks.)

**Verdict: the numbers are honest. Do not show the breaks to reviewers, but write tests for the gaps they found.
Do not land the comparison of base and head yet: it is easy to make it claim a wrong "Fixed".**

## Gaps in the tests that are still on main

Each break was put in, and the tests of seven packages and the related ones of `packages/basstler` still passed.
Worst first:

| | Where | What can go wrong unnoticed |
| --- | --- | --- |
| 1 | `PluginInstallation.published_releases` in `setup/plugin_updates.py` | Without the default address, the check for a new release has no repository in an ordinary session. |
| 2 | `Plan.from_mapping` in `plan/structure.py` | `landed_item_count` is dropped, so a plan's progress is wrong. The hub page's test compares the count with itself. |
| 3 | `ServiceMove.carry_out` in `plan_site/local_commands.py` | A running local site refuses every update, because it holds its own port. |
| 4 | `main` in `plan/item_brief.py` | The command prints nothing. |
| 5 | `refresh_site_workflow` in `plan_site/site_workflow_refresh.py` | The command does nothing. |
| 6 | `MaintenanceReport.from_pass`; `ForkBaseFastForward.onto` | Cleared labels, retargeted pull requests and landed branches are missing from the report; so is the reason for a refused push. |
| 7 | `GitHubPullRequestSource.from_environment`, `reads_mergeable_states` | Only the local site: it uses a label instead. |
| 8 | `PluginRoot.source_checkout`, the `packages/` half | A plugin next to only a `uv.lock` counts as a checkout. |
| 9 | `DefaultBranchSync.drop_stale_tracking_reference` | A wrong line after a rare failure. |
| 10 | `SuiteReads.record` | Hardly anything; a tool for developers. |

2, 4 and 6 are marked "changed since" in the report, and 1 "rewritten since"; the gaps are still there.

**Already covered, so the report is wrong or out of date:** the `uv.lock` half of `source_checkout`; a session
without a plan site; the spelling of `BASSTLER_REPOSITORY_URL`; `reads_check_states`.

## The claims

| Claim | Judge |
| --- | --- |
| Goals before building, tool frozen | Holds. One later change, for projects without a `docs` group. |
| 6 of 20; 17 of 18 right; 4 of 19; 4.5 minutes | Holds, counted again. |
| 11 of 32 pull requests measured, one after the planned stop | Holds. The report does not say that the late one, #533, gave 8 of the 19 breaks and 2 of the 4 real gaps. Without it: 2 of 11. |
| Under 10 minutes | Means little: the tool stops trying at 9 minutes, and skipped 277 test files on #533. |
| Verdicts on breaks and on "Fixed" | The judge read 9 and 5, and agrees with all. |
| Silent for about half of all bug fixes | Only when "Crashed before" counts as an answer. With "Fixed" alone it is silent for 70%. |

## Trying the comparison

- #613: two "Fixed", both right. #236: a real fix, but no "Fixed", only two "Crashed before".
- A small project with five tests of new features and no bug: **four were called "Fixed".** The causes: a missing
  base class, a new file, and a new command and a new option that run in another process. The
  report's one repair covers only the first.

## Recommendation

Write tests for gaps 1 to 5 first. The comparison is worth it only as a small check that shows "Fixed" and
"Crashed before" together and never calls a failed child process "Fixed". That may take 1,500 to 2,000 lines
and its tests, by the judge's estimate, and has to be measured on new pull requests.

**Not checked:** the other tests of `packages/basstler` and eight more suites, of which one could still notice a
gap; the comparison with a reader; the table of ways to break.
