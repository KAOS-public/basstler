## PR progress: #513 Record what each suite reads on main (piece 6 of #497)

Plan
- Wait for the judge's round 2 on 3a755b1e

Done
- Recorder, `--record-reads`, `Suite reads` workflow and tests; open points answered by the owner (all as recommended)
- Judge round 1 must-fix: `.git` reads counted and reported; `affected_tests.py` in the path filter
- Tests and Suite reads green on 3a755b1e (Suite reads 46 min); orchestrator told

Next
- Act on round 2; job time is 46 of 60 minutes, sharding is the fallback
