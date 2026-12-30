Plan
- Address the review of 2026-12-29 on #306.

Done
- Merged main, which has #305 and #308.
- 3551d70c2: the callee resolutions are a `SpecificityRule` family; `CalleeResolver` is gone.
- 3551d70c2: `UnprovenTarget` and `UnprovenDefinition` replace `None`.
- e523c73f9: `Definition` and `UnprovenDefinition` share the base `Callee`.
- Replied to and resolved the review thread; updated the description.

Next
- Tests of e523c73f9: read CI and the local affected suites.
- Merge this branch into #307 and the pull requests above it, and adapt #313's `inference` field and #319's `CalleeResolver` call.
