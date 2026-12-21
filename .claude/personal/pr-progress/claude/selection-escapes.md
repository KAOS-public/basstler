<!-- BEGIN-PR-PROGRESS -->
## PR progress: #520 (piece 9 of #497: escapes in the main-failure issue)

### Plan
- Failed suites as one `Suites failed` error annotation of the job; the record reads them back; with `--workspace` (tested commit + parent) it lists failed suites a pull request's selection (runs-no-suite) would skip, under Candidate escapes. README states the runs-no-suite rule.

### Done
- Judge must-fix at 7d364d3f: non-raising paged reads, a continue-on-error escapes step writing a file the record reads, tests for the degrade paths and wiring. Windows run 50872988516.

### Next
- 7d364d3f green (Linux 8/8, Windows run 50872988516 4/4), reported. Wait for the orchestrator.
<!-- END-PR-PROGRESS -->
