# What an independent judge found

The judge did not build the experiment. It read commit `20eb41e53` and recomputed the numbers.

**The result stands.** All 332 stored labels match GitHub, a second run gave the same decision on
every pull request, and neither the program nor the success numbers changed before the
measurement. "Drop it" follows from the numbers.

## Corrections to the report

1. **The labels of #66 and #210 do not contradict each other.** #66 renamed modules that the
   README, the setup guide and the hooks README tell people to run by hand. #210 renamed modules
   and removed a command that only workflows called. One reading fits #17, #66, #210 and #523:
   *a name counts when the user documentation tells people to type or write it.* #407 is the one
   loose end.
2. Counting every removed module and importable name as major flags 6 of the 7 majors, not 5,
   still with 54 false alarms.
3. #16 is judged too kindly: a file shipped to users was deleted, which the release rule names.
4. The program has a fault: options held in a settings class are not counted as command flags.
   For `basstler plan-site serve` it lists a flag `--settings` that does not exist, so removing
   the real `--port` would be called a patch.

## What is more useful than the program

Eight merged pull requests name a release in their description but never got the label, so they
went out as patches: #10, #120, #199, #211, #288, #399 and #411 say `release:minor`, and #223
says `release:major`. Comparing the description's *Release* section with the label finds them,
without looking at any code.

## Not checked

The claim that several thousand variants were tried, and 12 of the 21 disagreements beyond their
descriptions.
