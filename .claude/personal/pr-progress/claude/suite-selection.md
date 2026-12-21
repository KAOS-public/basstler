<!-- BEGIN-PR-PROGRESS -->
## PR progress: #518 (piece 8 of #497: choose the suites a pull request runs)

### Plan
- Record without bytecode (judge's point on #517). Choose suites from changed files: own areas, declared reads, git=true always; lock/pyproject/test_support/.github/scripts run all. Wire `--changed-since HEAD^1` into tests.yml for pull requests without `full-tests` only after the orchestrator settles the rules.

### Done
- Bytecode, selection behind `run --changed-since`, `--unread-file` switch (default runs every suite), summary table, tests. Pushed 22b0e90a, draft #518, Windows run 50856317477. Orchestrator: (a) safe variant accepted; rules, (b) and the unread-file rule with the user.

### Next
- Wait for the orchestrator's answer on the rules; then wire tests.yml (+ `full-tests` label, workflow tests), merge main, push, start Windows, report.
<!-- END-PR-PROGRESS -->
