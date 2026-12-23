# Protocol: can a program decide a pull request's release label?

Written and pushed before the program was built and before it was run on anything.

## Question

Every pull request carries a release decision: the label `release:minor` (a new feature or
capability), `release:major` (a command, flag, file or setting users rely on is removed or
renamed), or no label, which means a patch. A person decides it by reading the change.

**Hypothesis.** The decision follows from the difference between the *public surface* (the
named things users rely on) before and after the pull request: something removed or renamed
means major, otherwise something added means minor, otherwise patch. A program that reads
both versions as text, without running them, therefore reaches the label people gave.

## Public surface, first definition

Command groups, commands and their flags; skills; hooks; environment variables; fields of
configuration files and the configuration files themselves; setup steps; importable public
names. Which of these kinds count towards minor and towards major, and which names in them are
public, is what tuning may change.

## Data

- Every merged pull request whose base branch is `main`. The three merged into another branch
  are left out: they were released through the pull request that carried them to `main`.
- *Base* is the first parent of the merge commit, *head* the merge commit itself.
- *Truth* is the label on the pull request, read through GitHub's REST interface on
  2026-12-23. No release label counts as patch.

| Set | Rule | Pull requests | patch | minor | major |
| --- | --- | --- | --- | --- | --- |
| Tuning | number below 521, last digit not 6 or 7 | 237 | 164 | 70 | 3 |
| Held-out A | number 521 to 560 | 33 | 32 | 0 | 1 |
| Held-out B | number below 521, last digit 6 or 7 | 62 | 39 | 20 | 3 |

Held-out A was fixed in advance by the task, but holds no `release:minor` at all, so it can
only show false alarms. Held-out B is the further set, by a fixed rule on the number's last
digit. Only the *counts* of labels, and the numbers of the seven majors, were known when the
rule was chosen; the digits were picked so that three majors fall into B.

Tuning looks at the changes, titles and descriptions of the tuning set only. The seven majors
are #16, #66, #115, #275, #407, #412 and #523. Tuning may look at #115, #275 and #412; #16,
#66, #407 (in B) and #523 (in A) stay unseen until the measurement.

Known before writing this and not avoidable: the titles of #554 and #560, which stand at the
top of the history of `main`.

## Measure

The held-out sets are measured once, with the program as committed before that run. If a defect
found by that run is repaired later, the first numbers stay the result, and any later number is
reported beside them as *not* held out.

- **Exact agreement**: the program's answer is the label.
- **Baseline**: always answering the most common label, patch.
- Every disagreement is read by hand and described: what the program saw, what the label says,
  which looks right. Agreement is then counted a second time against that reading, reported
  apart; it never decides success.

## Success numbers

1. At least 80% exact agreement on held-out B (50 of 62) **and** on held-out A (27 of 33).
2. More exact agreements than the baseline on A and B together (more than 71 of 95). On A alone
   the baseline is 32 of 33, which leaves nothing to win, so A alone is reported, not required.
3. Every major caught: 7 of 7, with the seen and the unseen ones counted apart.
4. Every minor and major answer names at least one reason with its file and line.
5. Under 60 seconds for one pull request.

## What refutes the hypothesis

Missing number 1, 2 or 3. Missing 4 or 5 only means the program is unfinished.
These numbers are not changed after a result is seen.
