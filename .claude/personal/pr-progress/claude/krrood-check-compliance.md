## krrood check compliance - PR #523 (branch claude/krrood-check-compliance)

Plan
- Make basstler pass krrood check, except what conflicts with basstler's own rules; report findings on changed lines without blocking

Done
- Keyword-only, 101 renames, exceptions, docstrings; report-only CI step and manual pre-commit stage
- main merged three times (latest 737f7362); merge-probe CLEAN at e5225a75; every suite green locally and on neem-4
- CI at e5225a75: all Linux green; Windows shard 4 fails only test_a_merge_that_outlasts_the_deadline_is_waited_for, as main does (#535); shard 2 was a flake, green on rerun
- Left on purpose: typing imports (UP035), with_segments, 5 group classproperties, 2 TRY003 raises (shard plugin without krrood, regex import cycle)

Next
- Answer review; re-run on neem-4 with .container-home/run_suites.sh after each push
