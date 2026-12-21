<!-- BEGIN-PR-PROGRESS -->
## PR progress: #517 (piece 7 of #497, second change: declarations)

### Plan
- `[tool.basstler.suite-reads]` per distribution (root for test_support), parsed by the package map; tool probes (looked up, never opened) left out of records in core; join names undeclared reads, never fails on them.

### Done
- Tests first, then code; declarations from #514's recorded reads; README sentence. Pushed 0530e73d, draft PR #517, Windows run 50835068435.

### Next
- Read the `Suite reads` join on 0530e73d: fix declarations from the undeclared list it prints, push, re-check.
- When Tests, Suite reads and Windows are green: report number, head, Windows run id to the orchestrator.
<!-- END-PR-PROGRESS -->
