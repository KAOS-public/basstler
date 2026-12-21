<!-- BEGIN-PR-PROGRESS -->
## PR progress: #514 (piece 7 of #497, first change: shards of the recorder)

### Plan
- Split `Suite reads` into 4 shards, each writing one record per suite; one join job reports a missing or interrupted record as lost.
- Declarations in `pyproject.toml` wait for the owner's choice of format, in a later pull request.

### Done
- Shards, join, workflow, budget override, tests (Tests and Suite reads green at d592fcc4, 13 min wall).
- Round-1 must-fix at 25a0f2b8: records keep whether pytest ran every test; the join reports an interrupted one as lost.
- #515 fix committed locally on claude/suite-reads-windows-skip, not pushed: waits for the owner (AGENTS.md: never modify a failing test).

### Next
- Read CI on 25a0f2b8; report the head to the orchestrator.
- Once #515 merges, merge main into #514 and resolve the conflict in test_suite_reads.py.
<!-- END-PR-PROGRESS -->
