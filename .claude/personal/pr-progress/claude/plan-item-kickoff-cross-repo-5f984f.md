PR #439 (plan-graph/cross-repository-dependencies): depends_on names an item or a whole plan in another repository's plans, read live; unreadable is unverified, never ready.

Plan:
- Engine in basstler.plan; the save and the item brief read other repositories live.

Done:
- Parser, live reader, unverified dependency, validation, cross-repository cycles (44027826).
- Review fixes: site chip crash, case-insensitive repository match (4f0f92d4).
- Local: plan package, basstler plan + save hook, recommender and hub plan_site suites pass; ruff and code-rules clean.

Next:
- CI; review.
- Follow-up: deferred-dependency warning for other repositories.
