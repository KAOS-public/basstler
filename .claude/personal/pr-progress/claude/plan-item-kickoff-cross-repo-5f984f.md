PR #439 (plan-graph/cross-repository-dependencies): depends_on names an item or a whole plan in another repository's plans, read live; unreadable is unverified, never ready.

Plan:
- Engine in basstler.plan; the save, item brief and plan site read other repositories.

Done:
- Parser, live reader, unverified dependency, validation, cross-repository cycles (44027826); review fixes (4f0f92d4).
- Deferred warning across repositories (f9aab77f); site chips link into other listed repositories (6104cc95).
- Review: one PublishedPlanPages for linked plan pages; reader builds a Branch per repository (e62ed4c9); replied on all three threads.
- Local at e62ed4c9: plan 612, hub 728 (23 skipped) pass; ruff and code-rules clean.

Next:
- CI; review.
