# Report: can a program decide a pull request's release label?

*An independent judge confirmed the result and corrected some statements below, above all that the
labels contradict each other: read [JUDGE.md](JUDGE.md) with this report.*

**Answer: no, not well enough.** It missed two of the success numbers fixed in advance in
[PROTOCOL.md](PROTOCOL.md): 47 of 62 where 50 were needed, and 3 of 7 majors where all were
needed. The hypothesis is refuted.

## The problem

Every pull request carries a release decision: `release:minor` (a new capability),
`release:major` (something users rely on is removed or renamed), or no label, a *patch*. A person
decides it by reading the change.

## The idea

List everything users can name before and after the change: commands, flags, skills, plugin
scripts, environment variables, configuration keys, setup steps and so on. This list is the
*public surface*. Something gone means major, something new means minor, otherwise patch. The
program reads both versions from git as text. It never runs or imports them, so it is safe on
any pull request.

## Try it

From a checkout with the workspace installed (`uv sync --all-packages`):

```
python -m basstler.github.release_decision <base commit> <head commit>
```

For #275 it prints:

```
major: label the pull request release:major, because it
- removes or renames the command flag `basstler review-triage set-up-mark-viewed --on-every-pull-request` (src/basstler/review_triage/command_line.py:234 in the base)
```

`python experiments/release_label/measure.py held-out-a held-out-b` repeats the measurement.

## What was measured

*Held out* means not looked at while the program was adjusted. Set A is pull requests 521 to 560.
It has no minor at all, so set B was added by a fixed rule: numbers below 521 ending in 6 or 7.
The held-out sets were measured once, with the program of commit `2a06c926`.

| Success number | Needed | Result | Met |
| --- | --- | --- | --- |
| 1. Same answer as the label, set B | 50 of 62 | 47 of 62 (76%) | **no** |
| 1. Same answer as the label, set A | 27 of 33 | 27 of 33 (82%) | yes, exactly |
| 2. Better than always answering "patch", A and B | more than 71 of 95 | 74 of 95 | yes, by 3 |
| 3. Every major caught | 7 of 7 | 3 of 7 | **no** |
| 4. Every minor or major answer names a file and line | all | 17 of 17 | yes |
| 5. Time for one pull request | under 60 s | 11 s at most | yes |

- The three majors caught (#115, #275, #412) are the three looked at while adjusting. Of the four
  unseen ones (#16, #66, #407, #523) it caught **none**.
- On set A alone, always answering "patch" is right 32 times of 33, better than the program.
- Set B holds 20 minors; the program found 9.
- On the 237 pull requests used for adjusting, it agreed on 198 (84%).

## The disagreements

There are 21: 6 in set A and 15 in set B. I read the description and, where needed, the change of
each. In 3 the program looks right, in 18 the label does. Counted by that reading instead of by the
label, it is 28 of 33 on A and 49 of 62 on B, still short of 50. Only disagreements were re-read, so
this second count can only go up; it decides nothing.

| Pull request | Label | Program | What happened | Looks right |
| --- | --- | --- | --- | --- |
| #16 | major | patch | A skill's `--non-interactive` argument and a prompt file users copied are gone. Both exist only in prose. | label |
| #66 | major | patch | 20 modules run with `python -m` were renamed; the documentation tells users to run some by hand. The program saw it but does not count it, see below. | label |
| #407 | major | minor | A helper module and its flags were retired, not counted for the same reason; an added variable and template were. | label |
| #523 | major | patch | 103 methods of classes were renamed. The program reads classes and functions, not methods. | label |
| #56 | minor | major | The input `basstler_ref` of a workflow other repositories call was renamed. The description itself says this can be counted as major. | program |
| #6 | patch | minor | The first plan site: a new command and new pages. | program |
| #552 | patch | minor | The new command `basstler setup check`; left unlabelled because its plan said so for every piece. | program |
| #521 | patch | major | An input of a workflow only this repository calls. | label |
| #534 | patch | minor | A variable the shell scripts already read is now also declared in Python. | label |
| #551, #554 | patch | minor | Checks moved from shell to Python classes; users see no difference. | label |
| #96, #97, #187, #216 | minor | patch | New options or commands of modules run with `python -m`, not counted. | label |
| #17, #57, #77, #156, #406 | minor | patch | New behaviour under names that already existed, or a new part of a workflow. | label |
| #336 | minor | patch | A new class for other programs to import, not counted. | label |

## Why it fails

1. **A new capability often has no new name.** `depends_on` accepting a new form (#17) changes no
   name. While adjusting, 27 of 70 minors were missed this way or because of point 2.
2. **The labels do not agree on what users rely on.** #66 renamed `python -m` modules and is major;
   #210 did the same, and removed a command, and is a patch. Importable names are called internal in
   #17 and are the whole reason for major in #523. No single definition fits both.
   Looking back at all 332 pull requests (not a held-out result), counting every removed module and
   importable name as major would flag 5 of the 7 majors, but also 54 pull requests that are not.

## What it does not do

- It does not see changed behaviour, arguments described only in a skill's text, or methods.
- It does not read titles, descriptions or documentation.
- It knows basstler's own way of declaring commands and settings, not any other project's.
- The definition was chosen among several thousand variants on the adjusting set, all at or below
  about 84% there, so more adjusting of this kind is unlikely to help.
- Known before measuring: how many labels of each kind each set has, the numbers of the seven
  majors, and the titles of #554 and #560. The current `main`, which contains the held-out
  changes, was read while building.

## Recommendation

**Drop it** as a way to decide the label, and do not merge the code. As a mere reminder it is weak
too: of the 6 unlabelled held-out pull requests it objected to, 2 looked rightly objected to.

Worth keeping is what the labels showed: write down whether `python -m` modules and importable Python
names are something users rely on. That settles cases like #66 against #210 for people as well, and
this experiment should only be tried again after it.
