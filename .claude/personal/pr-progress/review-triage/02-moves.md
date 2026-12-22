## Review triage moves - PR #486 (branch review-triage/02-moves)

Plan
- Address open review threads: RestReview.commit Annotated wrapper, shared base for definitions, dedupe definitions.py with krrood check, dataclass rename sources, Path in moved_definitions, krrood Bounds for LineSpan, recorded_plans enum, DeclaredDistributions method, class for dict[str, Any] in conftest, GitCommit instead of str commits (review body)
- Test, push with maintenance push, watch CI, refresh description, answer threads

Done
- main (ddc3c9f3) merged at f64433fb, pushed; branch krrood-compliant (kw_only, `*`, keyword calls, docstrings, replace_* helpers)
- Completed split leftovers from review-triage-integration: AnnotatedType fields + single_class_name, RenameSource.finds_moves (tests added)
- Local suites green at f64433fb: review-triage 189, github 511, git 60, core 491, rules 290, reviews 238, stack 455

Next
- Review threads one by one
- Ask: RenameDetection.file_candidates is unused (from a later piece?) - remove?
