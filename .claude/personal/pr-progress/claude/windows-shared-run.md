<!-- BEGIN-PR-PROGRESS -->
## PR progress: #521 (piece 10 of #497: Windows on the shared run)

### Plan
- windows-tests.yml runs `affected_tests run` (per-suite envs, test_support included, status 5 closed), `selection` input. Pull-request choice (Q2: a/b/c) waits for the user; until then every suite runs on a ready PR, prose alone still none.

### Done
- Tests first (tolerance test removed with reason), workflows. Pushed 822fbca5, draft #521, Windows run 50877828376.

### Next
- Read the Windows run (per-suite envs on Windows, time vs 20-min timeout) and Linux Tests; report. Wire Q2 when the answer comes.
<!-- END-PR-PROGRESS -->
