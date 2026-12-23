# What was decided on #498 to #520

Recorded: 498, 504, 505, 506, 507, 508, 509, 510, 513, 514, 516, 517, 518, 520. The other
numbers change no Python under `packages/*/src`, or are not merge commits of `main`.

| Way | Changed functions drawn, #504 | #505 | the other 12 | Median steps shown | Most |
| --- | --- | --- | --- | --- | --- |
| entry first, path only | 15 of 84 | 11 of 19 | all found | 27 | 96 |
| entry first, path and neighbours | 15 of 84 | 11 of 19 | all found | 30.5 | 118 |
| coverage first, path only | 44 of 84 | 15 of 19 | all found | 27 | 170 |
| coverage first, path and neighbours | 44 of 84 | 15 of 19 | all found | 30.5 | 202 |

- **Choosing:** a tie, as neither way reaches 80% on #504 or #505 and both draw the same number
  on the other twelve. The protocol keeps the one with the higher entries: **entry first**.
- **Folding:** *path and neighbours* shows more and its median is at most 40: **kept**.

The counts are of the functions the tool's own survey found. The whole suites were not run for
all of these: a function only they reach lowers both ways alike, so it cannot change the choice.

Found and mended here: a step the change removed was called "run indirectly", because its name
was looked for in the new text of its caller only. The other 35 of 36 steps drawn at random
from these pages agreed with the code.

Nothing in the tool changed after the commit that adds this file, before #521 to #560 were
measured.
