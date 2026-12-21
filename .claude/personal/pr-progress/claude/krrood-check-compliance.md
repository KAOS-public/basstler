## krrood check compliance (branch claude/krrood-check-compliance, one PR)

Plan
- Keyword-only dataclasses and methods, every caller converted (krrood check: kw_only, `*`)
- Rename the 98 preposition-led functions to verb phrases (keep pathlib's `with_segments`, noted in PR)
- `typing` -> `typing_extensions`, add typing-extensions to each distribution, swap ruff's banned-api
- Fix TID252, TRY003, PLW2901, S101, ANN findings
- Docstrings: tests, the ~185 other definitions, 114 long docstrings, 5 comment blocks
- `[tool.krrood.check] exclude` the dataset; pre-commit hook and CI step on changed lines via `uv run --with krrood-development-tools`
- Label release:major (renames and keyword-only API)

Done
- Keyword-only declarations and call sites across ~740 files; 7 varargs methods take their named parameter after the varargs

Next
- Full suite run to green, then commit the keyword-only stage
- Renames
