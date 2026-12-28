## Plan
- Resolve a module below a project's `src` directory by its path there, so namespace packages get their full dotted path.

## Done
- Rebuilt on main (384ea177b) as one commit, e81adc4ff, and retargeted to main, as the user agreed; the merge probe reads clean there.
- Every suite run locally at e81adc4ff: all pass but `test_a_string_is_read_as_python_evaluates_it`, which fails on main too with Python 3.12.3.

## Next
- CI and review.
- #302 sits on the old branch: rebuild its one commit, c25c0b6c7, on this one.
