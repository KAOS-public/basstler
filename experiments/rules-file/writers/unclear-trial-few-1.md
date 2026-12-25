# Places with two readings (no test written)

1. Requirement 6, `set_tax`: bands given as tuples. "Anything else raises" may refuse them, or a tuple may pass as a pair.
2. Requirement 12, `taxfree`: the integers `1` and `0`. They equal `True` and `False` in Python, but are not these values themselves.
3. Requirement 11: a label removed with 0 and set again later. It may go to the end (order of the last setting) or return to its first place ("keeps its place").
4. Requirement 1: names and labels consisting only of blanks. "Non-empty string" accepts them literally; they may also be meant as empty.
5. Requirement 14: a caller changes the dictionary or a list inside a slip that was returned. "Always gives what it gave" may require copies, or say nothing about it.
