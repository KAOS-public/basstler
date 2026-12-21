<!-- BEGIN-PR-PROGRESS -->
## PR progress: #518 (piece 8 of #497: choose the suites a pull request runs)

### Plan
- #518 merges inert: selection behind `run --changed-since`, `--unread-file` default runs-every-suite, recording without bytecode. Wiring into tests.yml (+ `full-tests` label) is a small separate PR after the user answers on the rules.

### Done
- Judge must-fix done at ff9946bd (pycache prefix, rename+delete listing, default pinned), test first. Windows run 50857260091.

### Next
- Read CI on ff9946bd; when green, report number, head, Windows run id.
- After the user's answer: the wiring PR.
<!-- END-PR-PROGRESS -->
