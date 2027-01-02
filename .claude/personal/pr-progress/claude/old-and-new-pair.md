Issue #750: one generic class for the old and the new version of something.

**Plan**
- `OldAndNew` and `BaseAndHead` are two subclasses of `basstler.pair.Pair`, hashable (Tom, 2027-01-02).
- Convert every pair of the issue, parameters too, held as a field; one pull request.
- Mechanical changes in the description, split-mechanical, suites on neem-4, watch CI.

**Done**
- #814 is open, split: 5755a85de mechanical, 4c3f7743f the rest. Its tree is that of 3a54fea4c.
- All 15 suites passed on neem-4 at 29143c8a2; 3a54fea4c adds one test, its suite (review-triage) passed too.
- Triage reports of #733, #741, #797 and #806 byte-identical to main.

**Next**
- Watch CI to the end and fix failures; then review and merge by Tom.
