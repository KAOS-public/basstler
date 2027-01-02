### Plan

Issue #749: one generic `BaseAndHead[Side]`, held as a field, for every pair of base and head, parameters included (Tom, 2027-01-02), in one pull request.

### Done

- `basstler.git.base_and_head.BaseAndHead`, and every pair of the issue's table converted.
- Touched functions brought in line with the code rules; `code-rules check` and pre-commit pass.

### Next

- Run every suite on neem-4, push, open the pull request, watch CI.
