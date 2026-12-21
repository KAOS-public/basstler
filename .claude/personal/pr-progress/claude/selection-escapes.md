<!-- BEGIN-PR-PROGRESS -->
## PR progress: #520 (piece 9 of #497: escapes in the main-failure issue)

### Plan
- Failed suites as one `Suites failed` error annotation of the job; the record reads them back; with `--workspace` (tested commit + parent) it lists failed suites a pull request's selection (runs-no-suite) would skip, under Candidate escapes. README states the runs-no-suite rule.

### Done
- Tests first, code, workflow. Pushed 6405ddae (main fd237cf in), draft #520, Windows run 50867855327.

### Next
- Reported green at 6405ddae; wait for the judge, fix any must-fix, merge main, push, start Windows, report.
<!-- END-PR-PROGRESS -->
