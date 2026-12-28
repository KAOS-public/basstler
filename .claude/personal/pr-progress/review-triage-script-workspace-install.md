## Plan
- `scripts/review-triage.sh` installs basstler from a clone of its uv workspace.

## Done
- main (a272cb592) merged in at 55e0352b7; the merge probe reads clean there.
- Affected suites run locally at 55e0352b7: all pass but one core test, `test_a_string_is_read_as_python_evaluates_it`, which fails on main too with Python 3.12.3.
- Real installs with uv and with pip only both work on Linux.

## Next
- CI and review; not run on Windows by hand.
