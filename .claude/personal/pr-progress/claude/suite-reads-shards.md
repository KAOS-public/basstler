<!-- BEGIN-PR-PROGRESS -->
## PR progress: #514 (piece 7 of #497, first change: shards of the recorder)

### Plan
- Split `Suite reads` into 4 shards, each writing one record per suite; one join job reports a missing record as lost.
- Declarations in `pyproject.toml` wait for the owner's choice of format (open point), in a later pull request.

### Done
- Records, join command, workflow and budget override, with tests; pushed at d592fcc4, draft PR #514.

### Next
- Read GitHub's Tests and the sharded `Suite reads` run; put the recorder's wall time in the description.
- Post the open points comment and message the orchestrator.
<!-- END-PR-PROGRESS -->
