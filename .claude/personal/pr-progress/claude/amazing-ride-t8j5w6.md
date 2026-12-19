## Plan
- Resolve the review of KAOS-public/basstler#478 (no conflicts, CI green at 203f7c50; 8 open threads, 1 review body). User decided:
  - Drop `checks_whole_file`: every checker checks only the staged lines; the PR keeps "no paths -> the staged files".
  - Rename `CodeRulesCheck` to `CheckerSuite`.
  - Document that paths pick the files and `--all-lines` the lines, independently.
- Also: the test helper `CommittedFile` runs git through `GitCommandRunner`; keep `violations` a flat list (reply why).
- Reply to every thread; resolve only those acted on.

## Done
- Stack pass: success, branch up to date with main.

## Next
- Implement, run the rules tests, ruff, code-rules check; push via maintenance push; update description; reply to threads.
