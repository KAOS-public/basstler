# Protocol of the counted comparison

Written and pushed before the first counted run. Everything named here is on this branch at this commit.

## What is compared

Task: write functions that real changes later added to two projects, in a copy of each project from before those changes.

| Arm | Help |
|---|---|
| A | reading and searching the source |
| B | the same, plus every statement as plain text in a folder `STATEMENTS/` (without the marks of the checks) |
| C | the same as A, plus the tool `which_functions`: the program answers from the checked statements, each need and outcome marked checked, contradicted or unchecked |
| D | the program alone, no model: the question is the goal's text and the types in its signature, made by `scripts/goal_query.py` |

A, B and C use the same mid-size language model at the same effort with the same tools, the same time limit (900 s) and the
same prompt (`prompts/arm-bundle.md`, `prompts/arm-single.md`); only the sentence in `prompts/arm-<arm>.md` differs. No
prompt asks for reuse. The sentences of B and C say that their help finds existing functions, which itself nudges towards
reuse; a gain of B over A may come from that nudge.

## Projects and goals

- basstler at 806aa4de (2,557 stated functions) and pypdf at 1aef6fbb (535 stated functions).
- `goals/counted.json`, 56 goals, none used in a pilot: 40 "whole" (a later change's function that calls what the project
  has), 5 "missed" (a real author rebuilt what the project had; the claim survived a second reader), 11 "new" (a later
  change's function that called nothing of the project).
- A language model wrote the goal texts from the real functions and was told not to name or hint at existing ones.

## Settings

1. **Several at once (main)**: the goals of a project are shuffled once and cut into tasks of seven functions: 8 tasks, 3
   repetitions, 3 arms, 72 runs.
2. **One at a time**: 56 goals, 1 repetition, 3 arms, 168 runs.

Why the first is main: in pilots of one function at a time, plain search already reused rightly in 7 of 8 goals and the
arms did not differ. The first pilot of several at once left more undone (2 of 7 pypdf functions written by hand). In the
second pilot plain search again reached 15 of 16. **Plain search is therefore close to perfect here, and this
comparison can show a harm or a cost more easily than a gain.** That limit is known before the counted runs.

## Grading

`scripts/grade.py` gives all versions of one goal to a larger language model, in shuffled order, without the arm. It can
read the project. It says for each version: right, part or no reuse; wrong reuse (a project function that does not do what
is needed, is called wrongly or does not exist); stretches that repeat an existing function, with lines; and whether the
version does everything asked. The code is read, not run. A second pass with another order over 15 goals measures how
often the judge agrees with itself. I read 20 verdicts by hand, drawn at random, and report every one I disagree with.

Arm D is right at one if its first answer holds a known function, right in five if one of its first five does. For goals
nothing achieves, its first answer is always wrong, because it has no way to say "nothing"; whether its score separates
them is reported.

## Main measure and what would count as a gain

Share of the 45 reuse goals with right reuse, in the main setting, averaged over the repetitions of a goal.

- Text helps: B minus A is above zero, 95% interval above zero.
- Checking and answering helps beyond text: C minus B is above zero, 95% interval above zero.
- Otherwise the result is "no gain shown". A difference whose interval holds zero is reported as no difference shown, whatever its sign.

The interval draws whole tasks again (10,000 times). Eight tasks are few, so it is rough. Also reported, without a claim of
significance: wrong reuse, repeated code, correctness, seconds, dollars, tokens, steps, and how often the help was used.

`scripts/run_program_alone.py` asks arm D again with the checks ignored and with the purpose sentence alone: this shows
whether the checks or the needs and outcomes change any answer.

## Do the checks notice a statement that became false?

`scripts/test_staleness.py`: 10 functions per project, drawn at random from those of five lines or more with a stated outcome. A larger
model writes a change that makes a stated sentence false and, as a control, a rewrite with the same behaviour. Noticed: a
condition that held or was never judged is now contradicted. Also counted: harmless rewrites flagged, and what the
project's own tests notice without any statement. I read all 20 changes and report any that does not make the sentence false; they stay
in the count, marked.

## Stop rule

- Each run counts once. A run is repeated only if it failed for a reason outside the arm (the service refused or the
  machine stopped it), and every such repeat is listed. A run that wrote no file counts as no reuse.
- Stop when all runs are done, or at 24 December 2026 22:00 UTC, or when the counted runs and grades have cost 150 dollars. If
  stopped early, report only the repetitions complete in every arm.
- No goal, statement, prompt, setting of the program or measure changes after this commit. A fault found later is
  reported, and any extra analysis is marked as made afterwards.
- A run that read a path outside its own folder is dropped in all three arms and listed.
