PR #439 (plan-graph/cross-repository-dependencies): depends_on names an item or a whole plan in another repository's plans, read live; unreadable is unverified, never ready.

Plan:
- Parse <owner>/<repo>:<plan-id>/<item-id> and <owner>/<repo>:<plan-id> on DependencyReference (tests first).
- PlanDirectory reads another repository's notes branch live through RemoteBranch; unreadable gives UnverifiedDependency.
- Validation: cross-repository entries checked when readable, never fail a save when not.
- Cycle check walks across repositories; item brief reports is_verified.

Done:
- Branch, draft PR #439, item recorded in progress.

Next:
- Failing tests for the parser.
