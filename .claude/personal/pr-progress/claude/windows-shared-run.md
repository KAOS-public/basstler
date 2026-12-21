## PR progress: #521 (piece 10 of #497: Windows on the shared run)

### Plan
- windows-tests.yml runs `affected_tests run` (per-suite envs, test_support included, status 5 closed), `selection` input. Pull-request choice (Q2: a/b/c) waits for the user; until then every suite runs on a ready PR, prose alone still none.

### Done
- Workflows, tests. First Windows run found a CRLF bug in check-setup.sh's missing dependencies (fixed, test first) and shards near the 20-min timeout (now 30). Pushed 66a6710e, Windows run 50882724557.

### Next
- Reported green at 66a6710e (Windows 50882724557: 15.4/18.1/14.6/12.6 min). Wait for judge and Q2.
