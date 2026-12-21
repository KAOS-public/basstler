<!-- BEGIN-PR-PROGRESS -->
## PR progress: #516 (closes #515: Windows skip of the traced-run test)

### Plan
- Skip `test_a_traced_program_...` where `/proc/self/status` is missing (owner allowed on #515); fix what Windows then shows.

### Done
- Head 7d1346c1: the skip, and check-ignore with NUL-separated paths (test first). Linux Tests and Windows run 50823899386 green; reported to the orchestrator.

### Next
- After #516 merges: merge main into #514, push, dispatch Windows on it, report.
<!-- END-PR-PROGRESS -->
