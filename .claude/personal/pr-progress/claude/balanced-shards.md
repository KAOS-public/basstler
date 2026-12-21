## PR progress: #522 (xdist worksteal for the suites, #497)

### Plan
- `affected_tests run` calls pytest with --dist worksteal. Duration balancing dropped (orchestrator's decision: no measured gain).

### Done
- Cut down to the scheduler change and its test; title and description rewritten. Measured earlier: idle time per Windows shard 104-204 s to 12-31 s.

### Next
- Once #524 is merged: merge main, push, dispatch Windows, compare per-suite counts with main, report; small judge round.
