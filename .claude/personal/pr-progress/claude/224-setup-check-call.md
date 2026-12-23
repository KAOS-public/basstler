Issue #224, piece 7: six stacked pull requests, #554 (merged) to #559, this branch the last.

Plan
- Every setup check a class sharing the session start's reads; check-setup.sh a call of the command.

Done
- Both judges' points on #555 to #559 fixed, merged upward and pushed: #555 6a0353d5, #556 a780d8f2, #557 908e67d0, #558 b343c065, #559 35867960. Windows tests started on all five.
- The suites the changes reach pass on these heads, and the descriptions are published. Windows tests pass on all but #558, whose run was still going at 08:30 UTC.

Next
- A third look by a judge; fix what it finds on the branch that owns it and merge upward.
- After this piece, a pull request of its own removing the command lines and shell variables only tests use, which the owner agreed to.
