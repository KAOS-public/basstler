# Agent loops research

When an agent loop can run unattended: review as the bottleneck, review debt in a stack, splitting experiments, and the user's criteria as the loop's verdict. It is behind the plan-run, invariants, design-review, experiments and recurring-concerns plans of this repository.

- [loops-review-criteria.md](loops-review-criteria.md): the research, with its sources, copied from the rendered page.
- [not-carried-over.md](not-carried-over.md): the ideas of the plans agentic-loops and loop-review-quality that plan-run leaves out, with why.

Rendered page: https://claude.ai/artifact/RAaDwupvLXBY4A4fn7kqcd.

## Where each recommendation went

| Recommendation (section 8) | Plan items |
| --- | --- |
| 1. Done means the declared criteria hold | plan-run roadmap; plan-run/stop-rule; invariants/invariant-loop |
| 2. Competency questions first | invariants/competency-questions, safety-net-first; design-review/knowledge-accessibility |
| 3. Escape rate | plan-run/run-metrics; recurring-concerns/coverage-ledger |
| 4. Recurring comments become criteria | the recurring-concerns plan; design-review/recurring-findings-to-criteria |
| 5. Constrain, don't maximise | plan-run/stop-rule; invariants/quality-measurements |
| 6. The review-queue limit brought forward | plan-run/run-limits |
| 8. A declared measurement before an unattended experiment | experiments roadmap |

Recommendation 7, plans shaped for loops, is a habit of plan authoring and has no item.

## Sources by item

| Source | Section | Plan items it supports |
| --- | --- | --- |
| Little's law; Reinertsen (2009); Faros AI 2025; DORA 2025; METR's 2025 trial | 1 | plan-run/run-limits |
| ImpossibleBench (2025); METR on reward hacking (June 2025) | 6 | plan-run/protected-changes; change-evidence/test-weakening |
| Grüninger and Fox (1995) | 5 | invariants/competency-questions |
| Roy and Cordy (2007), clone types | 5 | design-review/duplication-detectors |
| Chidamber and Kemerer (1994); Marcus and Poshyvanyk (C3) | 5, 6 | invariants/quality-measurements; design-review/meaning-structure-gap |
| Sadowski et al. (Tricorder, 2015) | 5 | design-review roadmap; plan-run/run-metrics |
| Kalibera and Jones | 5 | change-evidence/benchmark-claims |
| Stacked changes in Gerrit (ESEM 2026); Poppendieck (2003) | 3 | recommendation 7 |
