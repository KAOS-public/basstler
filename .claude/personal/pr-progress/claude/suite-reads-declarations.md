<!-- BEGIN-PR-PROGRESS -->
## PR progress: #517 (piece 7 of #497, second change: declarations)

### Plan
- `[tool.basstler.suite-reads]` per distribution (root for test_support), parsed by the package map; tool probes (looked up, never opened) left out of records in core; join names undeclared reads, never fails on them.

### Done
- ee9010c2 green, its join named only the plan suite reading `.git/config`; 141ac783 declares git = true for plan. Windows run 50850789640.

### Next
- Read the join on 141ac783: expect no undeclared read. Then report number, head, Windows run id to the orchestrator.
<!-- END-PR-PROGRESS -->
