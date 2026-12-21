<!-- BEGIN-PR-PROGRESS -->
## PR progress: #517 (piece 7 of #497, second change: declarations)

### Plan
- `[tool.basstler.suite-reads]` per distribution (root for test_support), parsed by the package map; tool probes (looked up, never opened) left out of records in core; join names undeclared reads, never fails on them.

### Done
- 70565746 green; its join named only `.pdbrc` (waiting paths taken as opened). 1567e46a keeps how a waiting path was read (test first). Windows run 50842538284.

### Next
- Read the join on 1567e46a: expect no undeclared read. Then report number, head, Windows run id to the orchestrator.
<!-- END-PR-PROGRESS -->
