Issue #224, piece 7: six stacked pull requests, #554 (merged) to #559, this branch the last.

Plan
- Every setup check a class sharing the session start's reads; check-setup.sh a call of the command.

Done
- Every point of three judgements fixed and pushed: #555 6a0353d5, #556 a780d8f2, #557 908e67d0, #558 b343c065, #559 0104349f. #555 to #558 are judged fit and pass the Windows tests.
- #559's last fix: the notes setup reads the notes itself where a project's playbook leaves their checks out. Every suite passes on it. Descriptions corrected and published.

Next
- The orchestrator starts #559's Windows tests and has it judged again.
- After this piece, a pull request of its own removing the command lines and shell variables only tests use, which the owner agreed to.
