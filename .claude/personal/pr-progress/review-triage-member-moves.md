**Plan**
- Make #302 mergeable: main's version of everything that landed, plus the attribute moves only.

**Done**
- Merged main at b6b0a8236 and ported the attribute moves (ca434aba6); description and `release:minor` label current.
- Fixed three wrong proofs, each with a test: methods alike in text only, reads from a function's result, values following an unproven move.
- review-triage suite, ruff and code rules pass at ca434aba6; #297 goes from 76 to 33 files needing review.

**Next**
- Watch CI and the hub, rules and basstler suites at ca434aba6.
- User: review and merge; decide whether the shared-import rule stays stricter than main's.
- #303 onwards still sit on the old branch and need restacking.
