<!-- BEGIN-PR-PROGRESS -->
## PR progress: #517 (piece 7 of #497, second change: declarations)

### Plan
- `[tool.basstler.suite-reads]` per distribution (root for test_support), parsed by the package map; tool probes (looked up, never opened) left out of records in core; join names undeclared reads, never fails on them.

### Done
- 0530e73d green; its join named undeclared reads. 70565746: failed opens, digit arguments, root pyproject and own-area parents covered; README/LICENSE/NOTICE/uv.lock/AGENTS.md/scripts declared. Windows run 50839253013.

### Next
- Read the `Suite reads` join on 70565746: fix declarations from the undeclared list it prints, push, re-check.
- When Tests, Suite reads and Windows are green: report number, head, Windows run id to the orchestrator.
<!-- END-PR-PROGRESS -->
