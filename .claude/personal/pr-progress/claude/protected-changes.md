## Plan
- #778 (draft): `code-rules protected-changes`. Never mark ready or merge.

## Done
- Command, detector, tests, code review; the judge's four points and small ones repaired (2eb892cba, 1 January). Affected suites pass but for the known ssh test.
- The line-break test no longer makes a file, which Windows cannot (dd0729ce7): rules suite 659 passed, checks pass.
- Known, stated in the pull request: a project's own rule modules, what the listed CI files import, and a symlinked test's target are not seen.

## Next
- Push nothing more; the orchestrator session has the judge look again, then the owner reviews.
