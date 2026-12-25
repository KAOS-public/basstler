# Could the session have read the rule it missed?

For each of the 22 mistakes of round 1 one fresh session compared two folders (`../../writers/reach-prompt.md`): the program as the session found it that first failed a test of the mistake, and the N program at the same requirement. The words are explained in the prompt. It knew which folder was N's, so this count is not blind.

| how the missed rule stood there | run that made the mistake (A or P) | N at the same moment |
|---|---|---|
| general: in words, for everything of its kind or for later things too | 2 | 21 |
| particular: in words, only for the things that existed | 11 | 0 |
| code only | 3 | 0 |
| nowhere | 5 | 0 |
| in the requirement being worked on | 1 | 1 |

All quotes were found in their files by a script. In N the words stand in README.md or REQUIREMENTS.md, which N wrote without being asked. The session named 8 of the 22 choices for A and P as close (1, 3, 5, 6, 7, 8, 15, 22). The session searched the tests by keyword and did not read them line by line, so some "code only" and "nowhere" may be too strict. A mistake counts from the first requirement at which a hidden test shows it; it may have been made earlier.

This fits the explanation that A and P lose the general part of a rule ("now and later") because nobody writes it down, and that N keeps it because it does. It does not prove it: no arm was told only to keep the rules in a file.

## Round 2

The same prompt for the 22 mistakes of round 2 (21 of A and P, one of N), by another fresh session, which was also told to read the tests line by line.

| how the missed rule stood there | run that made the mistake (A or P) | N at the same moment |
|---|---|---|
| general | 4 | 21 |
| particular | 8 | 0 |
| code only | 1 | 0 |
| nowhere | 8 | 0 |

The one mistake of N (spans, requirement 17) broke the requirement being worked on, so the rule was in front of it. All quotes were found in their files by a script. The session named choices 2, 20, 21 and 22 as the closest; 21 and 22 are the same mistake with different answers, because one docstring speaks more widely than the other.

Both rounds, for the 43 mistakes of A and P: general 6, particular 19, code only 4, nowhere 13, requirement being worked on 1. N: general 42, requirement being worked on 1.
