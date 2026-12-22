## Review triage moves - PR #486 (branch review-triage/02-moves)

Plan
- Merge main (ddc3c9f3; brings #485 rule fixes and #523 krrood compliance), resolve 15 conflicting files
- Make the PR's own code krrood-compliant: kw_only dataclasses, keyword-only params, keyword calls, no preposition names, docstrings (scripts/krrood-check.sh --since main)
- Address open review threads: Annotated wrapper on RestReview.commit, shared base in definitions.py, dedupe with krrood check, dataclasses in file_moves/module_moves, Path in moved_definitions, krrood Bounds in python_source, recorded_plans enum, DeclaredDistributions method, dict[str, Any] class in conftest, commit-as-str class (review body)
- Test on neem-4, push with maintenance push, watch CI

Done
- (nothing yet)

Next
- Resolve merge conflicts
