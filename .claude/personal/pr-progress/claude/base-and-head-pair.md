### Plan

Issue #749: one generic `BaseAndHead[Side]`, held as a field, for every pair of base and head, parameters included (Tom, 2027-01-02), in one pull request.

### Done

- `basstler.git.base_and_head.BaseAndHead`, and every pair of the issue's table converted.
- It inherits krrood's `SubClassSafeGeneric` and is not frozen; one `noqa: UP046` (Tom, 2027-01-02), until cram2/cognitive_robot_abstract_machine#1321 is fixed.
- Every suite passes on neem-4 at f22c9fa5c, whose tree 874f8d2cd holds after the mechanical split of pull request 806.

### Next

- Watch the checks of 874f8d2cd; then it waits for review of that commit.
