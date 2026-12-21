## PR progress: #522 (xdist worksteal for the suites, #497)

### Plan
- `affected_tests run` calls pytest with --dist worksteal. Duration balancing dropped (orchestrator's decision: no measured gain).

### Done
- Cut down to the scheduler change and its test; title and description rewritten. Measured earlier: idle time per Windows shard 104-204 s to 12-31 s.
- #524 merged; main merged in, pushed 99c8a405, Windows run 50909664249.

### Next
- Compare per-suite counts of run 50909664249 and Linux Tests with main (tests run at 395ba59d), report; small judge round.
