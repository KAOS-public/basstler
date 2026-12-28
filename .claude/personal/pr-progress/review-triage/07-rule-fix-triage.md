## Plan
- Port the rule fix comparison onto main, so #491 merges cleanly.

## Done
- Main merged (384ea177b), 16 conflicts resolved, pushed as 58df27b3a; the merge probe reads clean there.
- Every affected suite run on the laptop: all pass but `test_a_string_is_read_as_python_evaluates_it`, which fails on main too with Python 3.12.3.
- The user agreed to push and to leave the pull request ready.

## Next
- CI and review.
- Triage takes 51 s against main's 9 s on #220: decide whether to speed up the rules' checkers.
- #494 and #495 still use `fix_module(module, path)` and need the same port.
