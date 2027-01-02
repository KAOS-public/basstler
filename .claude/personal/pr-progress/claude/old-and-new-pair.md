Issue #750: one generic class for the old and the new version of something.

**Plan**
- `OldAndNew` and `BaseAndHead` are two subclasses of `basstler.pair.Pair`, hashable (Tom, 2027-01-02).
- Convert every pair of the issue, parameters too, held as a field; one pull request.
- Mechanical changes in the description, split-mechanical, suites on neem-4, watch CI.

**Done**
- `Pair`, `OldAndNew` and the hashable `BaseAndHead` with tests.

**Next**
- Convert git, plan, rules and review-triage.
