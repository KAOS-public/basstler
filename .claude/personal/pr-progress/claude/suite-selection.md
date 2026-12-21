<!-- BEGIN-PR-PROGRESS -->
## PR progress: #518 (piece 8 of #497: choose the suites a pull request runs)

### Plan
- #518 merges inert: selection behind `run --changed-since`, `--unread-file` default runs-every-suite, recording without bytecode. Wiring into tests.yml (+ `full-tests` label) is a small separate PR after the user answers on the rules.

### Done
- Pushed 22b0e90a (main in), Windows run 50856317477. 32b4bcec's Tests run was cancelled by that push, not failed. A judge is on #518.

### Next
- Read CI on 22b0e90a; fix any must-fix from the judge; merge main, push, start Windows, report.
- After the user's answer: the wiring PR.
<!-- END-PR-PROGRESS -->
