<!-- BEGIN-PR-PROGRESS -->
## PR progress: #514 (piece 7 of #497, first change: shards of the recorder)

### Plan
- Split `Suite reads` into 4 shards with one record per suite; the join reports a missing or interrupted record as lost.
- Owner's answers (2026-12-21): one PR; declarations as `[tool.basstler.suite-reads]` (directory `paths`, `git = true`, test_support in root pyproject), probes listed once in core. Declarations follow in a new PR after #514 merges.

### Done
- Judged fit in round 2 at 25a0f2b8. #516 (closes #515) merged; main 7002ce5a merged into #514 at 93531731, pushed; Windows run 50827732361 dispatched.

### Next
- Read Linux Tests and Windows run 50827732361 on 93531731; report number, head and run id to the orchestrator.
- After #514 merges: start the declarations piece on a new branch from main.
<!-- END-PR-PROGRESS -->
