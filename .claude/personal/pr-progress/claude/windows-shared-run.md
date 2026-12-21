## PR progress: #521 (piece 10 of #497: Windows on the shared run)

### Plan
- windows-tests.yml runs `affected_tests run` (per-suite envs, test_support included, status 5 closed), `selection` input. Pull-request choice (Q2: a/b/c) waits for the user; until then every suite runs on a ready PR, prose alone still none.

### Done
- CRLF fix, 30-min timeout (green at 66a6710e). Judge must-fix: whole-package checks moved to the basstler suite with a guard (fc11a179), description corrected.

### Next
- Read Windows run 50887873049 and Linux Tests on fc11a179 (core+basstler counts); report to the orchestrator. Wire Q2 when the answer comes.
