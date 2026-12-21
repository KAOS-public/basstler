<!-- BEGIN-PR-PROGRESS -->
## PR progress: #514 (piece 7 of #497, first change: shards of the recorder)

### Plan
- Split `Suite reads` into 4 shards, each writing one record per suite; one join job reports a missing record as lost.
- Declarations in `pyproject.toml` wait for the owner's choice of format (open point 1), in a later pull request.

### Done
- Shards, join, workflow, budget override, tests; head d592fcc4. Tests and Suite reads green there (13 min wall).
- Description updated, open points posted, orchestrator told.

### Next
- Wait for the judge's verdict and the owner's answers; fix open points the orchestrator sends.
- #515 (Windows `/proc` read in test_suite_reads.py): only if the orchestrator asks for it here.
<!-- END-PR-PROGRESS -->
