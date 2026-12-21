## krrood check compliance - PR #523 (branch claude/krrood-check-compliance)

Plan
- Make basstler pass krrood check, except what conflicts with basstler's own rules; report findings on changed lines without blocking

Done
- Keyword-only dataclasses/methods and every caller; 98 renames; exceptions, test_support imports/asserts/annotations; every docstring; long docstrings shortened
- scripts/krrood-check.sh, report-only CI step, manual pre-commit stage, dataset excluded
- main merged in twice (latest e59fc87a) and brought in line; merge-probe CLEAN at e8437a3e; every suite green locally; PR #523 labelled release:major
- Left on purpose: 193 typing imports (UP035 conflict), with_segments (pathlib hook), 5 abstract group classproperties

Next
- Watch CI on #523 and answer review
