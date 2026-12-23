# Unstack: can the waiting pull requests go to main on their own?

**No, almost none can.** Of 70 waiting pull requests, git puts 5 on `main` without the ones below them, and 4 of
these can go. The stacks are real, and `main` moved on under them. **Recommendation: do not unstack the pile. Merge
`main` into the six pull requests where the conflicts start, and land a small part of the code, the part that names them.**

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

The four that can go, each as a patch in `changes/`, the easiest to read first:

| | Lines | Checks and tests |
|---|---|---|
| #602 Stop the notes fetches of a session start after 10 seconds of silence | 164 | pass; 4 of its tests notice when it is missing |
| #615 Let a session-start step write a section of `CLAUDE.local.md` | 361 | pass; 6 notice |
| #603 Follow the pointer to the notes' repository in Python | 566 | pass; 1 test and 1 whole suite notice |
| #579 Register each turn-end step on its own | 682 | pass; 1 whole suite notices |

To look at one on a branch of your own (`40e16e1b5` is the `main` they were tried on; #602 no longer applies to later ones):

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
| E | At least 5 proven ones of at most 400 lines | 5 | 2 (#602, #615) | **refuted** |

- **The simplest rivals.** "Git applies it, so it stands alone" was wrong in 2 of 9 cases: #619 loses a name, #434
  needs a value that the one below it changed. Step 2 caught the first, not the second. "It needs only the one
  directly below" holds for 1 of 51. Sorting all 70 by size finds none: the five smallest all conflict.
- **What is in the way.** For 63 of the 70, a conflict stays even with everything below kept, because pull requests
  below no longer apply to `main` themselves. They start mostly at #299 (18 of them), #487 (12), #464 (9), #455 (7), #235 (6).
- **"All but a small part"** looked possible for two (#600, #619). Both failed the proof.
- **The past** has no example of the kind asked for: of 353 merged pull requests 37 once held another open one, and
  none merged before it. So 28 of them were replayed instead; git let 5 through. #143 is too old to install here.
- **Two hours later**, after eleven merges, the finished command was run on that day's `main`
  (`data/two_hours_later.json`): 7 of 77 apply, four of them opened after the recording; #602 no longer does. A pull
  request stands alone while it is fresh, not for long.

## How far to trust it

- A, A2, C and E rest on all 70 and are far from their limits. B rests on nine cases: no rule should be built on it.
- Names do not show everything: not a changed value, nor which test folder sees a helper (#600).
- The proof was wrong three times before it was right: it ran no tests, it waited for ever, it used the running
  session's installation. Each fault is fixed, has a test, and is noted with its time in `HYPOTHESIS.md`.
- The session's installation was still in use when #602, #603 and #615 were each proven alone, and in three of the
  four past ones. The four together and #579 alone were proven again without it. `data/proofs.jsonl` marks each.
- Browser tests cannot run on this machine, here or on `main`; a change that breaks only those would be missed.
- The task named branches `experiment/unstack-<number>`. They were not pushed, because this session may push only its own
  branch without the user's word. `changes/<number>.patch` holds the same change, and the command above makes the branch.

## Recommendation

**Drop the unstacking, land the list of what is in the way.**

1. Now, without any new code: merge `main` into #299, #487, #464, #455, #235 and, since the last landing, #602: there the
   conflicts start. Until then nothing above them can be judged. Look at the ready ones above first.
2. A pull request of about 450 lines and its tests: `basstler stack stands-alone` with git alone. It says which
   waiting ones apply to `main`, and which pull request below is in the way of the others.
3. Only if you want to use it: a second one of about 500 lines, the proof (`--prove`).
4. Leave out step 2 with its smallest sets (about 1,000 lines) and the page. It changed the answer for one pull request.

The numbers come from `python experiments/unstack/measure.py`, which reads `data/`.
