# Plan in a day: report

State of 2026-12-23, 14:10 UTC.

**In one sentence:** in under five hours one builder made ten of the plan's twelve items and kept seven on one branch on
which the whole test suite passes. Only one item was called fit without conditions when first read, so the hypothesis is
**refuted**: building a plan this way is quick, but its result cannot be trusted unread.

## The problem

The plan `core-robustness` lists twelve cleanups of basstler's own code, its *items*. Done one pull request at a time, each
waits for a person before the next starts, so the plan stays open for weeks.

## The idea

Build every item on a branch of its own. A *judge*, another language model that sees only the diff and the item's text,
decides whether it does what the item asks. Merge the fit ones into one *integration branch*, one merge commit per item. An
item is *separable* when its tests pass with that item alone on main, so it can still land by itself. The loop is the command
`python -m basstler.plan.plan_run`; its state is `run.json` beside this file.

## After an independent reading, 14:50 UTC: land none of them now

A reader who had not built them merged the five candidates onto main `9217be82a`, one at a time.

- `review-timestamps-datetime`: leave. As written it refuses 34 of 294 saved review records, breaks a test that main has
  gained since, and still fails on a review not submitted, whose repair is a separate small change now.
- `has-remote-root`: leave. It removes two of three copies of one default, and tests nothing.
- `has-repository-meaning`: leave. Three public renames and a new rule, which two classes it does not change already break.
- `review-author-account`: good, but 35 open pull requests still import the class it removes, not one as said below. Git
  shows no conflict; each would fail on import. Wait until they are landed or closed.
- `workflow-template-values`: safe, a matter of taste, no hurry.

The recommendation below is the builder's, from before that reading.

## Recommendation

Land four, decide on one, send three back, throw two away:

- **Land** `review-timestamps-datetime` first, then `workflow-template-values`, `review-author-account` and
  `has-remote-root`. The first leaves out reviews that are not submitted yet.
- **Land if you accept the names:** `has-repository-meaning`.
- **Do not land as they are:** `report-key-models` and `pull-request-record-model` pass their tests but are too large to
  review; cut them first, as shown below. `file-key-models` is too large too, and breaks a test.
- **Throw away** `shared-field-mixins` (the judge's own first candidate: the least gain for the most structure) and
  `hub-registry-rename` (half done, never judged).

Take the branches, not the integration branch: main moved on by 140 commits, and the merged branch conflicts with it in 10
files.

## The items

See one with `git diff 30a3c5dad origin/experiment/plan-in-a-day-<item>`. Lines are added plus removed, generated files left
out. The conflicts are those with main `e7ba5a8c3`; `d8c9334c3`, which followed, gives the same numbers.
"Fit if" means the judge asked for changes. The changes were made, but **no judge read them again**; only the builder checked
them.

| Item | Judge | Corrected | What you say yes to | Conflicts with main | Lines |
|---|---|---|---|---|---|
| has-remote-root | **not fit**: it made the site classes read late | yes | one new shared field class, `HasRemoteRoot`; `HubSite` is left out | none | 41 |
| workflow-template-values | fit if one blank line goes | yes | `PlanSiteTemplate.render` and `PlanSiteWorkflow.template` are gone; four placeholders in the templates have new names | none | 265 |
| review-author-account | fit, one test asked for | yes | the public class `Author` is gone, without an alias, and pull request 374 imports it; deleted accounts are accepted | none | 119 |
| review-timestamps-datetime | fit if times are in UTC and unsubmitted reviews are left out everywhere | yes | times are times, not text; unsubmitted reviews and drafts are no longer reported; three recorded test answers got a `state` | 1 file | 306 |
| has-repository-meaning | fit if two fields are renamed | yes | `SiteRepository.repository` is `publisher`, `Remote.repository` is `addressed_repository`, `PersonalUpstream.repository` is `upstream`; one new rule in `AGENTS.md` | 1 file | 304 |
| report-key-models | fit if two lost behaviours return; too large | yes | the enums of report keys and `OperationReport` are gone; `Roadmap.summary` is `standing_rules`; `item_mode resolve` prints its last two keys in the other order | 2 files | 1313 |
| file-key-models | fit if an expression can be read again | yes, then **taken out: it breaks a test** | the enums of file keys and `PullRequest.from_board_entry` are gone; `PlanHub.from_mapping` is `from_json`; `ActionRequest.identifier` is `request_identifier`; a hub file with a wrong type is refused | 5 files | 1124 |
| pull-request-record-model | fit if a missing head fails clearly and a real answer is tested | yes | five classes and one alias are gone; `from_api(api_record=)` is `(pull_request=)`; assignees are accounts; answers without a state are refused; **two existing tests removed**, see below | 6 files | 1473 |
| shared-field-mixins | fit if four classes keep their title; first to throw away | yes, **not merged** | one rule of `AGENTS.md` reworded; new shared title classes | none | 299 |
| hub-registry-rename | **never judged** | no, **not finished, not merged** | renamed exceptions, fields and methods; the stored key, the workflow input and `--registry` keep their old names | 3 files | 812 |
| item-holds-plan | **not built** | | | | |
| frozen-item | **not built** | | | | |

**The two removed tests.** Both were in the tests of `pull-request-record-model`.
`test_every_field_is_named_by_the_key_the_api_answers_under` tested an enum that is gone; a new test against a recorded
real answer covers it. `test_from_api_without_a_head_reads_no_head_commit` said the opposite of what the code does now: a
missing head gave nothing and now fails. That is a change of behaviour, and yours to accept.

**Existing tests that changed.** Where a public name went away, the tests that used it now use the new one, so many existing
assertions are written differently. On the merged branch three tests also got a new name and body: two in `report-key-models`
(the wire format; the settings path, now read from a report built in the test, no longer from a run of the command) and one
in `pull-request-record-model` (assignees as accounts). The builder meant none of this to check less; the settings path test
does cover a shorter way through the code.

**The broken test.** `file-key-models` was merged, then taken out in `db12072e5`. The session start tests, which had not
been run on any item alone, expect a `TypeError` for a workflow file that holds only text. The item reads that file into a
checked model, which raises a `ValidationError`. The item fails that test alone too. Either the item keeps the old error or
you agree that the test changes; neither was done here.

**Where to cut the three large ones.** `file-key-models`: one pull request per kind of file, workflows alone.
`pull-request-record-model`: the model and its readers; stack and notes; site templates and assignees. `report-key-models`:
bootstrap with exit status; brief and readiness; mode, size and scope; stack.

## Against the numbers committed first

| Measure | Success | Result | |
|---|---|---|---|
| Items finished | at least 9 of 12 | 7 merged; **only 1** if "called fit" must hold without conditions | missed; refuted by the strict reading |
| Integration branch red | at most one item | one: `pull-request-record-model` was merged on top of the red `file-key-models`. The items were tested as two batches, of five and of three, not after each merge as planned | met |
| Items separable | at least 8 | 9 of the 10 built: they pass their affected tests alone. `file-key-models` does not. The three slow test folders ran only on the merged tree, not on the nine alone, and after the corrections only the changed packages ran again alone | met, with that gap |
| Finished items of at most 400 lines | at least 7 | 5 of the 7 merged | missed |
| Judged fit at the first reading | at least half | 1 of 9 | **refuted** (below a quarter) |
| Set aside after two fixing rounds | at most 3 | 0 | met |
| Hypothesis to last merge | at most 24 hours | 4 hours 10 minutes; the faulty item was out 36 minutes later | met |
| Whole suite on the final tree | passes | it passes at `db12072e5`; only this report and its state file changed since. The first try, with `file-key-models` in it, failed one test | met, after taking that item out |

## What was checked, and how

- Whole suite on the merged tree: every package, 13:34 to 14:07 UTC, two test workers, the shared computer under load. All
  passed but the few tests that skip themselves. It ran without `CLAUDE_CODE_REMOTE`, as in CI.
- One run failed because of the computer, not the code: 21 tests of `packages/notes` for `pull-request-record-model` could not
  create a git repository at 12:29 UTC. Run again on the corrected item, they pass.
- `basstler code-rules check` reads only staged lines, so on a clean branch it passes without reading any. Here it ran with
  each item's change staged, and once with the whole merged change staged (129 files, after a soft reset to `30a3c5dad`,
  undone afterwards). Both were clean, as were `ruff check` and `ruff format`.

## What it does not show

- That the corrected items are right. The judges asked for changes in eight of the nine items they read, one of
  them only a blank line, although the affected tests had passed. Nobody has looked
  for faults in the corrections.
- That they fit main as it is today. No item was tested on it.
- What a plan of new features would yield. These items mostly keep behaviour, so existing tests catch more than usual.
- The price without company. Up to seven agents shared four cores, so every time is too long.

## What an independent reader still has to check

1. The corrections of the items you land, first `review-timestamps-datetime`: are unsubmitted reviews left out everywhere?
2. The conflict resolutions in the merges `bb055c009` and `7ded0ae5a`, and the removal in `db12072e5`.
3. The tests that were removed or changed, named above, and the three recorded answers that got a `state`.
4. `has-remote-root`, which was judged not fit and then changed.

## Found on the way, not built

- Reading a pull request on which the reader has an unsubmitted review, with that reviewer's own access, ends in an error.
- `OwnedBlocker.write` calls `startswith` on a blocker, so a blocker written as a number crashes it, on main too.
- `PostedIssueComment.author_login` is text, though an account class exists.
- `api_root` is declared in three classes: `LiveProgressPage`, `PlanPage` and `SiteAddress`.
- Workflow files are parsed in three places; four models of a pull request's REST answer stand side by side, and two classes
  are named `PullRequestNumber`.
- Key enums remain: `TriggersKey`, `RequirementField`, `LiveStateKey`, `ItemRecordField`, `RankingStorageKey`.
- Test runs on one computer share pytest's temporary folder, which keeps only the last few, so parallel runs break each
  other. Setting `PYTEST_DEBUG_TEMPROOT` per run avoids it.
- The hook, plan and setup tests of `packages/basstler` are too slow to run per item.

## Cost

One building agent for the whole run, plus the judges, whose number only the agent that started them knows. The command
itself and its tests are 896 lines; its `merge` step was not used for the eight merges, which were made by hand: four
of them needed conflicts resolved.
