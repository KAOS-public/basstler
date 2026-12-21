<!-- BEGIN-PR-PROGRESS -->
## PR progress: #517 (piece 7 of #497, second change: declarations)

### Plan
- `[tool.basstler.suite-reads]` per distribution (root for test_support), parsed by the package map; tool probes (looked up, never opened) left out of records in core; join names undeclared reads, never fails on them.

### Done
- 141ac783: all green (Linux 8/8, Suite reads 16 suites, no undeclared, none lost; Windows run 50850789640 4/4); reported to the orchestrator.

### Next
- Wait for the judge round; fix any must-fix, merge main, push, start Windows, report again.
<!-- END-PR-PROGRESS -->
