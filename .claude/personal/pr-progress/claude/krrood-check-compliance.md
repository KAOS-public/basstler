## krrood check compliance - PR #523 (branch claude/krrood-check-compliance)

Plan
- Make basstler pass krrood check, except what conflicts with basstler's own rules; report findings on changed lines without blocking

Done
- Keyword-only (overrides too), 103 renames, exceptions, docstrings; rule fixes write keyword calls; report-only CI step
- main merged up to 041e7226; merge-probe CLEAN at a411d24e; CI green at a411d24e (Windows included); all suites green on neem-4
- @called_positionally only on the 12 library-called methods (user: keep markers only where it cannot be kw-only)
- Left on purpose: typing imports (UP035), with_segments, 5 group classproperties, 2 TRY003 raises

Next
- Answer review; test on neem-4 with scratchpad neem4_run.sh before each push
