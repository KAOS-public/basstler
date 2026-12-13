PR #439 (plan-graph/cross-repository-dependencies): depends_on names an item or a whole plan in another repository's plans, read live; unreadable is unverified, never ready.

Plan:
- Engine in basstler.plan; the save and the item brief read other repositories live.

Done:
- Parser, live reader, unverified dependency, validation, cross-repository cycles (44027826).
- Review fixes: site chip crash, case-insensitive repository match (4f0f92d4).
- Plan package tests, ruff and code-rules pass locally.

Next:
- Finish the local brief/save/hub suites; CI; review.
- Follow-up: deferred-dependency warning for other repositories.
