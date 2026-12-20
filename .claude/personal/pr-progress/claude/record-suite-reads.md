## PR progress: #513 Record what each suite reads on main (piece 6 of #497)

Plan
- Get the Suite reads run and Tests green on 89294eb4
- Put a real report sample and runner minutes in the PR body
- Post Open points; message the orchestrator with PR number and head

Done
- `affected_tests run --record-reads`, `basstler.suite_reads`, the `Suite reads` workflow and their tests
- First CI run: 23 min, basstler suite 16 min traced; reducer sped up 8x; reports folded; nested-strace test skips when traced

Next
- Wait for CI on 89294eb4
