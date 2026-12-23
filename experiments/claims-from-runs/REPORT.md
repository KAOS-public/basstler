# What do a pull request's tests prove? Reading it from runs

An independent judge checked this and tried the gaps on main: see [INDEPENDENT_JUDGE.md](INDEPENDENT_JUDGE.md).

**Result: three of the four goals were missed. Do not land this as it is.** The part that says
which new tests fail on the old code is nearly right and worth keeping, after one repair. The
part that looks for gaps in the tests is wrong too often to show to a reviewer.

## The problem

A pull request says "fixes X" and shows green tests. Green does not say that the new test
would have failed before. Nor does it say that any test would notice if the new lines were wrong.

## The idea

Nobody writes a claim. A tool runs the tests on the code before the change (the *base*) and
after it (the *head*), then breaks changed lines on purpose, one small wrong edit at a time.
It then says, for each test and each changed function:

- **Fixed**: the test fails on the base on its own check, and passes on the head.
- **New**: the test cannot run on the base, because what it needs is not there yet. No fix is shown.
- **Kept**: the test passes on both and runs a changed line.
- **Weakened**: the test checks less than before.
- **Not held**: a changed line was broken and no test the tool ran noticed.

## Try it

    .venv/bin/python -m basstler.claims 533

It writes one HTML page and one JSON file. [The page of #533](example/index.html) is an example,
with a head and hand-made checks added.

## Measured

Ranges in brackets are 95% intervals: what a larger sample could plausibly show.

| Goal, fixed before building | Measured | Result |
|---|---|---|
| 1. At least 70% of bug pull requests get a Fixed | 6 of 20 = 30% (15% to 52%) | **refuted** |
| 2. No Fixed claim is wrong, of at least 30 | 1 of 18 is wrong; only 18 exist | **refuted** |
| 3. At least 70% of Not held breaks are real gaps, of at least 30 | 4 of 19 = 21% (9% to 43%); only 19 exist | **refuted** |
| 4. The median pull request takes under 10 minutes | 4.5 minutes (0.3 to 9.1), 11 of 11 under 10 | **met** |

Goals 3 and 4, and part of 2, rest on **11 of the 32** held-out pull requests, the ones the tool
had not seen before. Time ran out for the other 21. The order was drawn at random beforehand, so
these 11 are a random part. #523 was left out from the start, as it edits 813 files mechanically.

**Why goal 1 failed.** Of the 14 bug pull requests without a Fixed:

- 8 add a name that their tests use, so the tests cannot run on the base and are New;
- 3 have a test that met an error on the base before its check. With these, 9 of 20 = 45%;
- 2 ran out of time before the changed tests started (#256, #292), and the page does not say so;
- 1 changes no test function.

**Why goal 2 failed.** In #534 a test helper is built on a class that the base lacks. The tool
puts a stand-in for a missing name, and Python dropped it there without an error. The test then
failed for that reason alone. It should be New. The other 17 were confirmed with plain pytest.

**Why goal 3 failed.** Of the 15 held-out breaks that are not real gaps:

- 5 change nothing that can happen;
- 5 are noticed by a test after all, confirmed by running it;
- 4 change only the time taken;
- 1 changes only a wording.

The "noticed" ones are the tool's worst fault: its sentence "every test that runs it still
passed" is false there. In 4 of the 5 the test starts another process, and the tool only sees
lines run in the test's own. In the fifth, time ran out before the test's file was reached.

In the bug pull requests, 11 of 30 drawn (of 51) are real: 37% (22% to 54%). Three of the
other 19 are noticed by tests the tool had no time to run.

**Which breaks to make.** On the same pull requests:

| Way | Tried | Time | Not held | Real, estimated | Real per minute |
|---|---|---|---|---|---|
| A few, chosen by kind of change | 331 | 16 min | 19 | 4 | 0.25 |
| All the usual ones | 419 | 18 min | 39 | 5 | 0.29 |

That is no real difference. The chosen way shows a reviewer half as many false alarms.

**Beside a reader.** A language model read only the diffs of ten pull requests, before any run.
It agreed with the runs on 55 of 61 tests (90%) and 69 of 73 breaks (95%), and named 4 of the 6
breaks that nothing noticed. On the wrong Fixed of #534 the reader was right and the tool wrong.
But always answering "noticed" would already match 67 of the 73, so the sample is too small to
say which is better. Nobody checked the other disagreements.

## What it does not do, and what was not done

- It reads Python only. It does not follow code into another process.
- It says that something changed, not whether the change is the fix the title promises.
- **The checks "by hand" were made by language models, not by a person.** Those of Fixed rest
  on plain pytest runs (`results/fixed-runs/`). Those of breaks were made by reading. For each
  break said to be noticed, the named test was then run with the break: 24 of 25 did fail. The
  25th did not, so that break counts as a real gap.
- That no test at all notices the real gaps rests on the tool's runs and on reading. A run of the
  session-start and setup test files against the four held-out gaps was too slow and was
  stopped without a result, so some of these gaps may still be noticed by a test nobody named.
- Held-out runs were first to stop at 13:20 UTC and went on to 13:33, for one more pull request.
- `basstler code-rules check` still reports three findings in `probe.py`: it reads and writes
  text without `TextFile`, as it is copied alone into other environments. The full test suites
  and the pre-commit hook were not run on this branch; the tool's own tests pass.
- Every other change of plan is under "Deviations" in [PROTOCOL.md](PROTOCOL.md).

## Recommendation

**Drop the breaks. Land only the comparison of base and head, in small steps**, if a check
that a "bug" pull request has a test failing before it is wanted. Its value is a fact a reader
can only guess, but expect it to be silent for about half of all bug fixes.

1. The runner: the head's tests on the base's code, with the repair for a missing base class
   and a test of it. It must also say which changed tests it had no time to run.
2. The verdicts Fixed, Crashed before, New, Kept and Weakened, with the JSON document.
3. The command and the page.

Before landing, step 1 should be measured again on pull requests not used here. Go back to the
breaks only once tests that start another process are counted. Even without those false alarms,
4 of 14 would have been real, still far from 70%.

## Real gaps found in merged code

Each line can be broken as said, and no test was found that notices. The code is as it was when the pull
request merged. **On main** marks code that still stands there on 23 December 2026; whether a test
was added since was not checked.

In the held-out pull requests:

- `packages/core/src/basstler/plugin_root.py`, `PluginRoot.source_checkout` (#533, **on main**):
  no test tries a folder with only a `uv.lock` or only a `packages/` directory. With either half
  of the condition gone, a plugin copied into another project is taken for a basstler checkout.
- `packages/hub/src/basstler/plan_site/session_start_steps.py`, `SiteWorkflowUpdate.prepare`
  (#541, **on main**): without the check for "no plan site", the step raises on a released build.
  `test_nothing_is_asked_of_a_remote_where_the_notes_list_no_plan_site` is meant to catch this,
  but passes, because an unreleased build stops earlier.
- `packages/hub/src/basstler/plan_site/site_workflow_refresh.py`, `refresh_site_workflow` (#541,
  **on main**): the command can do nothing at all; its tests cover only cases with nothing to write.
- `packages/notes/src/basstler/setup/environment.py`, `SetupBasstlerVariable` (#534, **on main**):
  a wrong spelling of `BASSTLER_REPOSITORY_URL` goes unnoticed.
- `packages/notes/src/basstler/setup/session_start_steps.py`, `PluginUpdatesReport.run` (#534,
  rewritten since): no test leaves `BASSTLER_REPOSITORY_URL` unset, as an ordinary session does.

In the bug pull requests:

- `update_service` in `plan_site/local_commands.py` (#429, **on main** as `ServiceMove.carry_out`):
  no test updates a service that is running and so holds its own port.
- `DefaultBranchSync.drop_stale_tracking_reference` in `maintenance/default_branch_sync.py` (#413,
  **on main**): no test makes the deletion fail; the summary could then say it was deleted.
- `GitHubPullRequestSource.from_environment` in `github/pull_request_source.py` (#268, **on main**):
  nothing holds that `reads_check_states` and `reads_mergeable_states` are passed on.
- `MaintenanceReport.of_pass` in `maintenance/report.py` (#247, changed since): no test holds the cleared
  labels, the pull requests to retarget or the landed branches in a real report.
- `Plan.from_mapping` in `plan/structure.py` (#430, changed since): `landed_item_count` can be dropped.
- `main` in `plan/item_brief.py` (#268, changed since): the command can print nothing.
- `ForkBaseFastForward.onto` in `maintenance/fast_forward.py` (#296, changed since): the reason for a
  refused push can be dropped.
- `refresh_merge_workflow` in `plan_site/merge_workflow_refresh.py` (#284, since removed).

While tuning: `SuiteReads.record` in `packages/core/src/basstler/suite_reads.py` (#513): removing
`self.move(process, directory)` leaves 38 tests passing.

## Recompute

`numbers_of_report.py` prints every number from `results/` and `data/`; its output is in
[results/numbers.txt](results/numbers.txt). The verdicts, each with its reason, are in
`data/checks-*.json`. `check_fixed.py` and `check_noticed.py` redo the plain pytest runs.
