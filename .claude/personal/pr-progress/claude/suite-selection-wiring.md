<!-- BEGIN-PR-PROGRESS -->
## PR progress: #519 (piece 8 of #497, second change: turn the selection on)

### Plan
- tests.yml passes `--changed-since HEAD^1 --unread-file runs-no-suite` to linux-tests.yml for a pull request without `full-tests`; workflow tests; README.

### Done
- Pushed ba089778 (main 02b561d merged), draft #519, Windows run 50862857643. Judge round expected (turns skipping on).

### Next
- Read CI on ba089778: the shards' summary should say every suite runs (a `.github` change). Report number, head, Windows run id; fix the judge's must-fix if any.
<!-- END-PR-PROGRESS -->
