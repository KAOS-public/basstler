## Plan
- Resolve the review of KAOS-public/basstler#478. Decided with the user: drop `checks_whole_file` (no commit is blocked on untouched code); rename `CodeRulesCheck` to `CheckerSuite`; document that paths pick the files and `--all-lines` the lines.

## Done
- 8c263c46: whole-file option removed, rename, `--all-lines` help, test helper `NewRepositoryFile` runs git through `GitCommandRunner`; no-paths test now stages a new file. 192 `packages/rules` tests, ruff, format and code-rules check pass locally.
- Merge probe at 8c263c46 against main cce2503a: CLEAN. CI at 8c263c46: not checked (running when last read).
- Description rewritten; every thread replied to; resolved the 4 acted on (opposite-case test, classproperty, blocking untouched code, --all-lines).

## Next
- Open threads waiting on the reviewer: typed git API (2 threads; now tracked in basstler-packages/domain-type-sweep), `violations` returning a mapping, the explanation of dropped violations.
- The review page's class sheet showing no docstrings or links is the review-page tool's, not this branch's.
