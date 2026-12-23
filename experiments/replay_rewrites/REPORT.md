# Repeating main's rewrites on open pull requests

**Drop the program, and do not use it once either. Give each pull request you want to keep to an
agent of its own, and run the tests at the end. For the next mechanical rewrite of main, land the
program that makes it first, and run it over the open branches the same day.**

`rewrites.html` shows it in pictures.

## The problem and the idea

On 23 December 82 of 122 open pull requests conflicted with `main`. The change that cost most was
#523: it made every method take its arguments by name, and each open branch still held the old
spelling. The idea was not to merge that, but to run the same rewrite on the branch with a program and
join the two there. The program names the arguments at each call; where it cannot tell, it changes
nothing and says so.

## What came of it

Files that began to conflict with #523:

| Pull requests | Merging #523 | Repeating it |
|---|---|---|
| 19 the command brings as far as #523 | 106 | 21 |
| 45 it does not: an earlier conflict stops it | 584 | 151 |
| all 64 | 690 | 172 |

**The second row is not on offer.** It holds only once somebody has resolved every earlier conflict of
these 45; in #383, for one, the command stops at #404. The 690 are 61 different files, counted once
for each pull request.

**No conflict does not mean done.** The program itself lists places it was not sure of in 6 of the 11
files it spared in #487, 6 of 12 in #301 and 6 of 16 in #495. Only #455 and #496 end up to date with
the tests of the packages they touch passing. #456 and #457 fail 4 and 7 tests, and #466, taken as far
as it came, 12.

**The saving shrinks.** At a later `main` a reviewer counted, merging against repeating: #464 7 files
with 14 places against 4 with 9; #383 5 with 11 against 2 with 3; #370 8 with 23 against 8 with 19.

## The simpler rivals

**A fresh agent with no tool**, one for each pull request, run by the coordinator:

| | Result | Time | Tokens |
|---|---|---|---|
| #464 | Up to date with `main` at 14d07201b; 6 files resolved by hand; `core` (572) and `hub` (951) tests pass | 18 minutes, 10 of them lost to a rules check over all files | 118,000 |
| #383, a smaller model | Up to date with the same `main`; 5 files resolved by hand; `github` (554), `stack` (465), `reviews` (242), `notes` (387), `plan` (666) and `hub` (951) tests pass | 34 minutes | 142,000 |

Note: #383 is not fully checked. The tests of `packages/basstler` were cut off by a time limit at about
a quarter, without a failure until then. No result was reported for the packages not named here, such
as `core`, `git` and `rules`; the pull request changes no file in them.

The program stops in #464 with 3 files left, and in #383 at #404. The hard part of #464 was a decision,
as main and the branch had added the same file; no program takes it. In #383 the agent also edited 4
files that had *no* conflict, to fit main's new signatures: work a count of conflicts does not show.
Two of two is still not a rate, and no fresh reader has read either result.

**mergiraf**, a program git calls to merge a file, which knows Python's syntax. 8 pull requests come
through without a conflict, and at least 5 of them are wrong:

- #455 to #458, which crossed #523: calls still pass by position what main takes by name.
- #617, behind ordinary changes only: main and the branch had each added a check against overwriting
  unread notes to `save-personal-notes.sh`. The result keeps both, and a test of main's fails.

A fresh reader found #621 right. #615 and #616 pass what was run, which leaves out the hook tests that
caught #617. Of git's own options none brings one through; the drivers wiggle and weave bring 1 and 2.

## Against the numbers written first

All five are refuted. The "test half" is the half the method was not settled on.

| | Written first | Measured |
|---|---|---|
| H0 | A rewrite is what most of them conflict with first | 19 of 82, all #523 |
| H1 | 40 % come through with nothing left | test half 0 of 62; the other half 1 of 18, 4 with mergiraf |
| H2 | None of those is wrong | 2 of 4 wrong (#456, #457) |
| H3 | Twice as many as the best rival | rival 3 of 62, this 0 |
| H4 | The program gives 60 % of the rewritten files exactly | 408 of 775 (53 %) |

## What the program does not do

- It knows only #523. The older large rewrites have no program.
- It skips test data (`dataset/`) and methods handed over without a call, and does not say so.
- **Running it again in the same folder overwrites the branch `refreshed` there**, where you would be
  resolving conflicts. Copy your work to a branch of another name first.

To try it (25 seconds, pushes nothing):
`.venv/bin/python experiments/replay_rewrites/replay.py refs/pull/496/head /tmp/refreshed-496`.
Finished results: `experiment/refreshed-496`, and `experiment/refreshed-455`, made with mergiraf too.

## Recommendation

1. **Drop the program.** Its seven modules are 1,851 lines for one rewrite that will not come again.
2. **One agent for each pull request you want to keep**, with the tests run at the end.
3. **For the next mechanical rewrite**, three small pull requests or steps: the program; the rewrite
   alone, with nothing made by hand; the program on every open branch the same day.
4. **No mergiraf**, neither across a rewrite nor for ordinary changes.

## Data

`cost.py` prints the numbers from `data/`, except these. H4's come from `reproduction.py`. The rows for
19 and 45 are sums over `files_left.tsv`, by whether #523 is the pull request's first conflict in
`conflicts.tsv`. The 61 files and the places listed in #487, #301 and #495 were recounted with throwaway
scripts. The reviewer's and the agents' numbers are as they reported them.

- `conflicts.tsv`: `conflicts.py`. `files_left.tsv`: `files_left.py`, which steps straight to #523 as
  the command does not, before a repair of the program.
- `replays.tsv`: `measure.py`, the first run (`frozen`) and the one after the repair (`repaired`).
- `tests.tsv`: `check_result.py`, and the notes test of #617 by hand. The other tests of
  `packages/basstler` were run on no result.
- `rivals.tsv`: `git merge-tree` with each option or driver.

`ruff check` reports 18 uses of `assert` (S101) in the experiment's tests, which the project allows only
under `packages/`.
