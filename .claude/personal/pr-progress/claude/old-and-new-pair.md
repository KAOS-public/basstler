Issue #750: one generic class for the old and the new version of something.

**Plan**
- `OldAndNew` and `BaseAndHead` are two subclasses of `basstler.pair.Pair`, hashable (Tom, 2027-01-02).
- Convert every pair of the issue, parameters too, held as a field; one pull request.
- Mechanical changes in the description, split-mechanical, suites on neem-4, watch CI.

**Done**
- Everything converted; commit 3a54fea4c. Suites on neem-4: 14 of 15 pass at 29143c8a2, `basstler` still running.
- Triage reports of #733, #741, #797 and #806 byte-identical to main.

**Next**
- Open the pull request, run split-mechanical, watch CI to the end.
