### Plan

Issue #749: one generic `BaseAndHead[Side]`, held as a field, for every pair of base and head, parameters included (Tom, 2027-01-02), in one pull request.

### Done

- `basstler.git.base_and_head.BaseAndHead`, and every pair of the issue's table converted.
- Touched functions brought in line with the code rules; `code-rules check` and pre-commit pass.
- Every suite passes on neem-4 (hub at a414a7e01, the others at befb32840); pull request opened.

### Next

- Watch the checks of the pull request and fix what fails; then it waits for review.
