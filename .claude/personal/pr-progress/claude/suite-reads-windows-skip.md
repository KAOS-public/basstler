<!-- BEGIN-PR-PROGRESS -->
## PR progress: #516 (closes #515: Windows skip of the traced-run test)

### Plan
- Skip `test_a_traced_program_...` where `/proc/self/status` is missing (owner allowed on #515).

### Done
- Pushed at 2d10c935 (fix + main merged), draft PR #516. Windows run 50821367602 showed a recorder bug (check-ignore line breaks on Windows).
- Fixed at 7d1346c1 (NUL-separated check-ignore, test first); Windows run 50823899386 dispatched.

### Next
- Read Linux Tests and Windows run 50823899386 on 7d1346c1; report number, head and run to the orchestrator.
- After #516 merges: merge main into #514, push, dispatch Windows on it, report.
<!-- END-PR-PROGRESS -->
