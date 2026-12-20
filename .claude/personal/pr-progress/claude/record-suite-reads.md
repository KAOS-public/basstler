## PR progress: #513 Record what each suite reads on main (piece 6 of #497)

Plan
- Get Tests and Suite reads green on 3a755b1e, then send the orchestrator the head

Done
- Recorder, `--record-reads`, `Suite reads` workflow and tests; open points posted
- Judge round 1 must-fix: reads of `.git` now counted and reported (e6fe2c8c), tests first
- Owner took all three recommendations; `affected_tests.py` added to the pull_request path filter (3a755b1e)

Next
- Wait for CI on 3a755b1e
