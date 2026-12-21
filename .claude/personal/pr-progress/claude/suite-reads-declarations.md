<!-- BEGIN-PR-PROGRESS -->
## PR progress: #517 (piece 7 of #497, second change: declarations)

### Plan
- `[tool.basstler.suite-reads]` per distribution (root for test_support), parsed by the package map; tool probes (looked up, never opened) left out of records in core; join names undeclared reads, never fails on them.

### Done
- 1567e46a's join still named `.pdbrc`: strace's padded results broke the parser (from #513). ee9010c2 parses the result after the last " = " (test first). Windows run 50846351792.

### Next
- Read the join on ee9010c2: expect no undeclared read. Then report number, head, Windows run id to the orchestrator.
<!-- END-PR-PROGRESS -->
