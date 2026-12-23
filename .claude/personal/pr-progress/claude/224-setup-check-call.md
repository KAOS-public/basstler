Issue #224, piece 7: six stacked draft pull requests, #554 to #559, this branch the last.

Plan
- Every setup check a class sharing the session start's reads; check-setup.sh a call of the command.

Done
- All six pushed; all suites passed on every head; Linux green; Windows red on #557 to #559.
- Fixes for the Windows failures committed locally, not pushed: #557 bb5f4a1e, #558 1d27ae82, #559 cd0c919d.

Next
- Wait for the two judges' points, fix them on the branch that owns them, merging upward; then all suites on every changed head, one push per branch, Windows tests again, and the descriptions of #557 to #559.
- Ask the owner whether the entry points listed under "Left for you to decide" in #559 can go.
