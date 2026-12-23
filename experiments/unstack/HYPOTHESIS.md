# Unstack: the hypothesis

Written 23 December 2026, before anything was built and before any stacked pull request was applied to
`main`. This file is not edited afterwards; dated notes are only added at its end.

## The problem

Of the open pull requests, more than half cannot merge only because they are opened on the branch of
another open pull request. A few pull requests hold up most of the others. The experiment on the open
pile found that being built on an open pull request goes with getting stuck: 26 of 29 and 22 of 31 such
pull requests were still open after a week, against about one in nine of the others. Nobody knows how
many of the waiting ones really need what lies below them.

Counted from GitHub's record while this was written: 119 are open, **70 are stacked** (the task named 65,
counted this morning). They hang on nine bottom pull requests: #299 (18), #559 (12), #486 (12), #464 (9),
#455 (7), #235 (6), and #371, #582, #631 (2 each).

## The idea

Take each stacked pull request's own change alone, put it on today's `main`, and ask three questions, each
only of those that passed the one before:

1. **git**: does it apply without a conflict?
2. **names**: does it use a definition, file, command or test helper that `main` lacks and a pull request
   below brings?
3. **proof**: do the checks and tests pass in a scratch checkout?

Where it needs something, name the smallest set of pull requests below that it needs.

## Words used

- **Below**: the open pull requests between a stacked one and `main`, following the branches they are
  opened on. All of them together are its **declared chain**.
- **Own change**: what its branch changes since it left the branch it is opened on.
- **Own tests**: the tests in the test files it adds or changes.
- **Proven**: in a checkout of `main` plus only the own change, *all* of these hold:
  1. `ruff check`, `ruff format --check` and `basstler code-rules new-crossings` find nothing `main` does
     not have, and the generated files (`AGENTS.md`, `hooks.json`, skills) and `uv.lock` are up to date;
  2. in the test suites of every distribution it changes, no test fails that passes on `main`;
  3. its own tests pass, and at least one of them fails once everything but the tests is put back to `main`.
- **Proven without a test of its own**: 1 and 2 hold, and it brings no test. Reported apart, because 3 says
  nothing then. It counts as proven only if it changes no code (documents only).
- **Stands but for a small part**: it is proven after leaving out files that hold at most 20 % of its
  changed lines. The files are named. Counted apart, never as standing alone.
- **Collides with `main` itself**: its own change conflicts even with its whole declared chain below it,
  so unstacking is not what it lacks.
- **Smallest set**: pull requests below, none of which can be left out without a conflict or a missing
  name. It is found with steps 1 and 2 and then tested with step 3.

## The hypotheses, with the numbers that count as success

| | Claim | Success | Simplest rival, measured too |
|---|---|---|---|
| A | Many need nothing below | at least 30 % of the 70 are proven alone | today's practice: all wait, so 0 % |
| B | Step 2 predicts step 3 | of those step 1 lets through, step 2 names the result of step 3 in at least 85 %, **and** at least 10 points more often than the rival | "git applies it cleanly, so it stands alone" |
| C | The others need less than they declare | in at least half of the rest, the smallest set is shorter than the declared chain | "it needs only the one directly below" |
| C2 | The smallest set is right | step 3 passes on `main` plus the set plus the own change in at least 80 % of those tried | the declared chain |
| D | Those that stand alone do not break each other | all proven ones merged into one scratch branch, in the order the command gives: at most 10 % conflict, and the checks and tests of all of them together pass | any order: by number |
| E | The way out is worth walking | at least 5 proven ones have at most 400 changed lines, so one person can read each at once | sorting all 70 by size |

*The rest* in C are those that need at least one pull request below; those that collide with `main`
itself are counted apart, and so are those with a single one below, whose set cannot get shorter.

The rival of B is reported on its own as well: how often a change git applies cleanly then fails the proof.

## Settling and testing the rules

The rules of step 2 are settled on the **23** pull requests whose bottom one has an even number (#464, #486,
#582). They are then frozen in a commit and tested once on the **47** of the other chains (#235, #299, #371,
#455, #559, #631). Whole chains are kept together, so that nothing learnt from one member is tested on its
neighbour. A, C, C2, D and E need no settled rule and are reported on all 70, with both halves beside them.

How sure: with 70 pull requests, a share near 30 % is uncertain by about 11 points either way, and members
of one chain resemble each other, so it is less sure than that. If step 1 lets 25 of the 47 through, 85 %
is uncertain by about 14 points.

## The check against the past

The task asks for stacked pull requests that merged in another order than their stack, or moved to `main`
before it. That was counted first, because it decides what can be checked: of the 353 merged pull requests,
37 held the commits of another open one at some time, and **none** of them merged without it. History holds
no answer of the kind wanted, and that is a finding.

Instead the method is replayed: each of those 37 is put on `main` as it was just before the one below it
merged. Step 2 is then compared with step 3, as in B, with the frozen rules and the old code. Success: 85 %
again. Where the old code cannot be installed or tested here, the case is left out and counted.

## What refutes it

- A: fewer than 21 of 70 proven alone. Then the stacks are real, and landing the bottom ones is the only way.
- B: below 85 %, or within 10 points of the rival. Then steps 1 and 3 suffice and step 2 is dropped.
- C: in more than half of the rest the whole chain is needed.
- D: more than 10 % conflict, or a test fails only in the combination.
- E: fewer than 5. Then the user gains little today, whatever A says.

## Already seen when this was written

The list of open pull requests with their branches and numbers, the reports of the experiments on the open
pile and on endless waits, and the count of past merges above. No own change was applied to `main`, no
conflict, name or test result of a stacked pull request was looked at.

## Notes added later

**23 December 2026, 10:45 UTC: step 1 has been run, and it changes how step 2 can be settled.** Of the 70
own changes, 5 apply to `main` without a conflict (#579, #602, #603, #615, #619). A can therefore no
longer succeed. All 5 are in the half kept for testing; the half meant for settling has none. So the rules of
step 2 are settled on the replayed past pull requests with an even number instead, and tested once on
the replayed ones with an odd number and on today's 5. While step 2 was being programmed, its answer for
these 5 was printed once (one of them, #619, is said to use a removed name); no proof has been run on
any of them, and the rules are not changed because of them.

**23 December 2026, 11:00 UTC: "needs what lies below" and "`main` moved on" have to be told apart.** The
smallest sets on `main` were computed for all 70 with the unsettled rules. For 65 of them something
conflicts even with the declared chain kept, mostly because the bottom pull request itself no longer applies
to `main`. So on `main` C can be judged on two pull requests only, and "it conflicts" does not say
that a change needs what lies below it.

Added, before computing it: every question is asked a second time on the **start of the stack**, the
latest commit of `main` that the pull request's branch holds. There every pull request below applies, so a conflict
can only come from leaving one out.

| | Claim | Success |
|---|---|---|
| A2 | Many need nothing below, `main`'s own moves aside | at least 30 % of the 70 are proven alone at the start of their stack |
| B | as before, now with cases to settle on | as before; settled on the even half (and the even past ones), tested on the odd half (and the odd past ones) |
| C at the start | The others need less than they declare | in at least half of the rest, the smallest set is shorter than the declared chain; those with one below left out |

A2 is no substitute for A: such a pull request still has to be redone on today's `main`, and the number of files
it conflicts in there is given beside it. In the replay of the past, "below" are all landings on `main` from
the parent's to just before the pull request's own. Left out there, because the parent did not land on `main` on its own
before it: #201, #386, #397, #482, #555 to #558 and #597. That leaves 28.

**23 December 2026, 10:52 UTC: correction and one more question.** The times written on the two notes above were
estimates and are wrong: git recorded them at 10:40 and 10:41 UTC. The order of events they describe is right.

Seen so far besides what they say: at the start of their stacks, all 23 of the even half need their whole chain,
always because git finds a conflict. Step 2 was never reached there. No result of the odd half has been read;
its search was started with the rules of commit e6d7398d, and runs again if those change.

A conflict in git means that two changes touch the same place in a text, not that one uses what the other brings.
So one more question is asked of all 70, **exploratory: it has no success number and refutes nothing above.** At
the start of its stack, which pull requests below does the own change need *by name*? One below is needed by name
when it adds a file that the own change goes on to change, or declares a definition, file or test helper that the own
change newly uses and the start of the stack lacks. The rest of the chain is then held only by neighbouring text.
What is only held by text is not proven to stand alone; it is where somebody could redo the change by hand.

**23 December 2026, 11:33 UTC: the rules of step 2 are frozen, unchanged since commit e6d7398d.** They were
settled on three replayed past pull requests, all that git applies cleanly in that half: #538 and #544 are
proven alone, as step 2 said, and #434 fails a test although step 2 found nothing missing. It needs a value the one below it
changed (the repository's new address), and no name says so. The rule "git applies it cleanly" is right in
the same two, so step 2 has added nothing yet. No rule was added for one case. An earlier proof of #434 and #544 that
"passed" had run no test at all, because two suites cannot be loaded in one run; that was a fault of the proof,
found by counting the tests, and is fixed.

"But for a small part" was computed for the even half: none of the 23, on `main` or at the start of the stack.
No result of the odd half has been read, except step 1 and step 2 on `main` as said above.

**23 December 2026, 12:35 UTC: two faults of the method, found while the proofs ran, and a second look at today.**

- The proof had no time limit. #602 gives up on a silent remote after 10 seconds; without that change its own test
  waits for ever, and so did the proof. One test may now take 300 seconds, then it counts as failed.
- "Own change" also held what a branch had merged from `main` when the branch below it had not merged that yet. Of the
  70 recorded ones this concerns #491 (3,074 lines, really 1,174) and #495 (5,638, really 3,740). Asked again, both
  give the same answer on `main`. At the start of the stack both now conflict even with everything below them, so
  they and #238 above them leave the count of C there. The recorded search is not run again.
- `data/two_hours_later.json` is the finished command's answer at 12:32 UTC, after two batches of eleven pull requests
  had merged. It was not planned here; it shows how fast an answer goes stale.

**23 December 2026, 13:00 UTC: "stands but for a small part" fails its proof both times it was tried.** #600: its
tests take a fixture that only the left-out `conftest.py` brings into their suite; step 2 knows that a fixture exists,
not which suite sees it. #619: the file left out uses, as `main` has it, something #619 moves away. The second was a
mistake of the program, which took "left out" for "in order"; it is corrected and tested. The first stays. The note
before this one was written at 12:33, not 12:35, and it means eleven pull requests in two batches together.

**23 December 2026, 13:18 UTC: the proofs on `main` so far do not count and are run again.** The session that ran
them sets `BASSTLER_PYTHON` and two more variables, so some tests used that session's installation of basstler instead
of the checkout's. It showed when #579 failed 107 tests saying that the installation lacks a requirement; the 27 of
them tried again without the variables pass. Such a fault can hide a failure as well. The proof now removes the
variables. The replayed past ones ran with them too and are run again only if time allows.

**23 December 2026, 14:16 UTC: the report is corrected after a reader who had not worked on it checked it.** The count
holds: git applies 5 of 70. These were wrong:

- The advice to merge `main` into six pull requests was never tried. Tried now, with every conflict resolved for one side or
  the other, it frees 0 of 18 above #299, 0 of 11 above #487, 0 of 7 above #455, at most 1 of 9 above #464 and 1 of 6
  above #605. Only above #235 one side frees all 6. The advice is withdrawn, and so is the one to land the command.
- "The stacks are real" said more than a conflict can show. The names speak against it, and the report left them out.
- #602 stopped applying because its branch changed, not `main`.
- #579 lands 356 lines in 13 files, not 682 in 24, so E finds 3 instead of 2. It stays refuted.

The page `unstack.html` was corrected by hand; `page.py` would write it without these corrections.
