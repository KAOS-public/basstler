# Unstack: can the waiting pull requests go to main on their own?

**No, almost none can.** Of 70 waiting pull requests, git puts 5 on `main` without the ones below them, and 4 of
these are proven to work there. The others cannot be moved **by git without conflicts**. That does not mean that they
need what is below: by the names they use, 8 of the 70 build on nothing below, and 40 of 60 need less than their chain.
**Recommendation: drop the code and keep this finding. Decide for each stack whether it is still wanted; if so,
restack it from the bottom up, if not, close it.**

*Corrected on 23 December 2026, 14:16 UTC, after a reader who had not worked on it checked the report. The first version
advised merging `main` into six pull requests to free the rest. That was never tried, and it is wrong: see below.*

## The problem

When this was recorded (23 December 2026, 10:37 UTC) 119 pull requests were open. 70 of them were **stacked**: opened
on the branch of another open one, so they cannot merge before it. Nobody knew how many really need what is below.

## The idea

Take a pull request's **own change**, what its branch adds to the one below, put it alone on `main`, and ask:

1. **git**: does it apply without a conflict?
2. **names**: does it use a name (definition, file, test helper) that `main` lacks?
3. **proof**: do the checks and the tests of every package it changes pass, and does a test it brings fail once the
   change is taken away?

## How to try it

    basstler stack stands-alone                                    # all of them, steps 1 and 2: about 2 minutes
    basstler stack stands-alone --pull-request 603 --prove         # one, with checks and tests: about 10 minutes
    basstler stack stands-alone --page out.html                    # the same as a page

`unstack.html` beside this file is the page of the recorded ones: open it in a browser.

The four that could go to the `main` of 10:37 UTC, each as a patch in `changes/`, the shortest first:

| | Lines | Checks and tests |
|---|---|---|
| #602 Stop the notes fetches of a session start after 10 seconds of silence | 164 | pass; 4 of its tests notice when it is missing |
| #579 Register each turn-end step on its own | 356 | pass; 1 whole suite notices |
| #615 Let a session-start step write a section of `CLAUDE.local.md` | 361 | pass; 6 notice |
| #603 Follow the pointer to the notes' repository in Python | 566 | pass; 1 test and 1 whole suite notice |

On the `main` of 14:09 UTC (`9217be82a`) git still applies the patches of #579 and #615, and no longer those of #602 and
#603. #602 was closed at 13:54 UTC; #673 replaces it. No test has run on that `main`.

To look at one on a branch of your own (`40e16e1b5` is the `main` they were tried on):

    git switch -c experiment/unstack-602 40e16e1b5
    git show origin/experiment/unstack:experiments/unstack/changes/602.patch | git apply --index

## What was measured, against the numbers committed first

| | Claim | Needed | Found | |
|---|---|---|---|---|
| A | Many stand alone, proven | 30 % of 70 | 4 (6 %); git alone lets only 5 through | **refuted** |
| A2 | The same on the `main` their stack started from | 30 % of 70 | at most 6 (9 %) apply; not proven | **refuted** |
| B | Step 2 predicts step 3 | 85 %, and 10 points better than git alone | 8 of 9 against 7 of 9; on the ones kept for the test 6 of 6 against 5 of 6 | met, but on six cases only: **no real answer** |
| C | The rest need less than their whole chain | half of them | on `main` 1 of 2; where the stack started 19 of 51 (37 %; 19 of 48 after the correction noted in `HYPOTHESIS.md`) | **refuted** |
| C2 | The smallest set found is right | 80 % proven | not run, for lack of time (3 cases: #580, #583, #584) | **not answered** |
| D | Those that can go do not break each other | 10 % conflict at most, tests pass | no conflict, in the order the command gives or by number; the four together pass the checks and 4,458 tests | **confirmed**, for four |
| E | At least 5 proven ones of at most 400 lines | 5 | 3 (#602, #579, #615) | **refuted** |

- **The simplest rivals.** "Git applies it, so it stands alone" was wrong in 2 of 9 cases: #619 loses a name, #434
  needs a value that the one below it changed. Step 2 caught the first, not the second. "It needs only the one
  directly below" holds for 1 of 51. Sorting all 70 by size finds none: the five smallest all conflict.
- **Conflict is not need.** A conflict in git means that two changes touch neighbouring text. Asked by name, 8 of 70
  build on nothing below and 40 of 60 need less than their chain. This question was added later and has no success
  number. Such a change could be redone by hand on `main`; nobody has shown that it then works.
- **What is in the way.** For 63 of the 70, a conflict stays even with everything below kept, because pull requests
  below no longer apply to `main` themselves. The conflicts start mostly at #299, #487, #464, #455 and #235.
- **Merging `main` into those does not free the rest.** Tried in memory at 14:15 UTC, with every conflict resolved
  once for the one side and once for the other:

  | Merge `main` into | Files in conflict | Above it | Of those free of conflicts then |
  |---|---|---|---|
  | #299 | 49 | 18 | 0 or 0 |
  | #487 | 18 | 11 | 0 or 0 |
  | #464 | 7 | 9 | 0 or 1 |
  | #455 | 4 | 7 | 0 or 0 |
  | #235 | 31 | 6 | 0 or 6 |
  | #605 | 4 | 6 | 1 or 1 |

  The reader also merged `main` into #455 by hand: none of the 7 above it applied. By their count at least 30 of
  these 57 stay blocked however the conflicts are resolved, because their chain conflicts in a file nothing below touches.
- **"All but a small part"** looked possible for two (#600, #619). Both failed the proof.
- **The past** has no example of the kind asked for: of 353 merged pull requests 37 once held another open one, and
  none merged before it. So 28 of them were replayed instead; git let 5 through. #143 is too old to install here.
- **Two hours later**, after eleven merges, the finished command was run again (`data/two_hours_later.json`): 7 of 77
  apply, four of them opened after the recording. #602 does not, because its branch had changed: it merged those
  below it and grew from 164 to 860 lines. The first version blamed `main` for that, wrongly.

## How far to trust it

- A, A2, C and E rest on all 70 and are far from their limits. B rests on nine cases: no rule should be built on it.
- Names do not show everything: not a changed value, nor which test folder sees a helper (#600).
- The proof was wrong three times before it was right: it ran no tests, it waited for ever, it used the running
  session's installation. Each fault is fixed, has a test, and is noted with its time in `HYPOTHESIS.md`.
- The session's installation was still in use when #602, #603 and #615 were each proven alone, and in three of the
  four past ones. The four together and #579 alone were proven again without it. `data/proofs.jsonl` marks each.
- The reader found faults in the command that are left in: an empty change counts as "applies" (#617 has 0 lines); a number that is no
  pull request is called "not stacked"; so is one opened on a branch without an open pull request. It counts the lines
  of the branch, not of what would land (#579: 682 instead of 356), and `measure.py` prints E as 2 for that reason.
  One of its tests fails when `__pycache__` lies in the `stacked-changes` test data.
- Browser tests cannot run on this machine, here or on `main`; a change that breaks only those would be missed.
- The task named branches `experiment/unstack-<number>`. They were not pushed, because this session may push only its own
  branch without the user's word. `changes/<number>.patch` holds the same change, and the command above makes the branch.

## Recommendation

**Drop the code, keep the finding.**

1. For each stack, decide whether it is still wanted. If it is, restack it from the bottom up and expect conflicts at
   nearly every level: 49 files for #299 alone, 31 for #235, 18 for #487. If it is not, close it. #235 is the only one
   tried where one careful merge might free everything above it.
2. #579 (by now opened on `main`) and #615 are open and still apply alone. Run their tests on today's `main` before landing them.
3. Land none of the code. Which heads merge into `main` is answered by `git merge-tree --write-tree main <head>` in a
   loop: 115 heads in 5 seconds, where this command takes almost 2 minutes. For one branch
   `basstler.sh stack merge-probe` already says it. What the command adds, names and proofs, changed the answer for
   one pull request (#619).

The numbers come from `python experiments/unstack/measure.py`, which reads `data/`. Those of the correction (the table of
merges, the patches on later commits, the loop) were read by hand and are not in `data/`.
