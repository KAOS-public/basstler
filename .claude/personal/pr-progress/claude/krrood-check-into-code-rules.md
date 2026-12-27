## Plan
- `basstler code-rules check` does everything `krrood check` does; then a cram2 PR deletes `krrood check` and uses basstler.

## Done
- krrood's checkers moved (cram2 #1307 included), `--since`, `exclude` and `disabled-rules` in `[tool.basstler.code-rules]`.
- CI and pre-commit run it instead of `krrood check`; `scripts/krrood-check.sh` removed.
- The user agreed to move the input file of `test_checking_fails_when_code_breaks_a_rule` out of the excluded dataset.
- Kickoff review ran: all 7 findings fixed. The user agreed to widen the except in `ImportedModule.module`.
- Class scopes are qualified-name parts, never `None`, as the user asked.

## Next
- All suites on neem-4 and CI green on the review's fixes, then mark ready (the user's call).
- After a basstler release: the cram2 PR. krrood's rule texts stay there as a ruleset in a `basstler_playbook.py`; rename `[tool.krrood.core-boundary]` to `[tool.basstler.core-boundary]`; #1307 is superseded.
