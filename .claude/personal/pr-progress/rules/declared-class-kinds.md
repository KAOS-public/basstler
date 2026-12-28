## Plan
- A checked rule: every class is a dataclass, or names krrood's `Interface` or `Mixin` among its own bases; classes with a base the project does not control, and pydantic models, are exempt (the user's wording).

## Done
- Rule, checker and tests; draft #737 at 0c1fbaf24.
- Every affected suite run on the laptop: all pass but `test_a_string_is_read_as_python_evaluates_it`, which fails on main too with Python 3.12.3.

## Next
- CI, then mark ready (the user's call).
- krrood counts as outside code unless the user says otherwise; 207 classes on main are of no declared kind and stay until touched.
