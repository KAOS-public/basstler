<!-- BEGIN-PR-PROGRESS -->
## PR progress: #518 (piece 8 of #497: choose the suites a pull request runs)

### Plan
- #518 merges inert (selection behind `run --changed-since`, default runs-every-suite). Then the wiring PR from local branch claude/suite-selection-wiring (cc5a3b85): tests.yml passes `--changed-since HEAD^1 --unread-file runs-no-suite` to linux-tests.yml for a pull request without `full-tests` (the user chose rule 4 as written).

### Done
- Judge must-fix at ff9946bd, reported. Wiring committed locally with workflow tests and a README paragraph.

### Next
- Confirm CI green on ff9946bd to the orchestrator. After #518 merges: rebase the wiring onto main, push, open the draft PR (say runs-no-suite is the user's choice), start Windows, report.
<!-- END-PR-PROGRESS -->
