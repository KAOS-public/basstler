# Repeating main's rewrites on open pull requests

**Do not land this. Use it once, now: the pull requests still behind #523 are spared three of
four files it made conflict. After that, land a rewrite of main by itself, made by a program,
and run that program on the open branches the same day.**

`rewrites.html` shows it: what each change of main cost, and each pull request before and after.

## The problem

On 23 December 122 pull requests were open and 82 of them conflicted with `main`. Some of that is
nobody's disagreement. #523 changed 813 files so that every method takes its arguments by name; each
open branch still held the old spelling.

## The idea

Do not merge into the result of such a rewrite. Merge the branch with `main` from just before it,
run the same rewrite on the branch, and join the two there. The program written for this repeats
#523: it makes parameters keyword-only, names the arguments at each call and applies the renames.
Where it cannot tell, it changes nothing and says so.

## Try it

It works in a clone of its own and pushes nothing. About 25 seconds:

    .venv/bin/python experiments/replay_rewrites/replay.py refs/pull/496/head /tmp/refreshed-496

It says what it stepped across, where it could not tell, where it stopped and which files are left
for you. Two finished results are pushed as proof: `experiment/refreshed-496`, and
`experiment/refreshed-455`, which also needed the merge driver described below.

## The result against the numbers written first

"Test half" is the half of the pull requests the method was not settled on. Pull requests opened on
one another form a *family* and are not independent.

| | Written first | Measured | |
|---|---|---|---|
| H0 | A rewrite is the first thing most of them conflict with | 19 of 82, all #523 | refuted |
| H1 | 40 % come through with nothing left | test half: 0 of 62. Settling half: 1 of 18, or 4 with the merge driver below | refuted |
| H2 | None of those is wrong | 2 of 4 wrong as first run (#456, #457) | refuted |
| H3 | Twice as many as the best rival | rival 3 of 62, this 0 | refuted |
| H4 | The program gives 60 % of the rewritten files exactly | 408 of 775 (53 %); 623 (80 %) apart from docstrings | refuted |

**Why so few come through.** Nearly every pull request also conflicts with ordinary changes, before
or after #523. Of the 11 in the test half that #523 alone stopped, 3 got past it and stopped at the
next change, #614. The other 8 stop because #523 also held changes made by hand (new exceptions, a
moved import), which no program repeats.

**What was wrong.** In #456 and #457 one class was given another's argument name, silently; that
is repaired, with a test. What remains: in the same two, `held.write(...)` still
passes its argument by position, and 4 and 7 tests fail. The command names that place as one it
could not tell, so nothing is hidden, but a person has to fix it. #455 and #496 pass every test of
the packages they touch.

#466, taken as far as it came, just before #614, fails 12 of its own tests: 6 at a place the
command lists, 3 in a test data file it skips without a word, and 3 from an ordinary change of main
that any merge would have broken it with. **A file without a conflict is not yet a right file.**

**What it does save: files.** This was not a hypothesis; it was measured afterwards on every
pull request behind #523.

| Files that began to conflict with #523 | |
|---|---|
| merging it | 690, in 64 pull requests |
| merging it with mergiraf | 605, in 54 pull requests |
| repeating it | 172 |

On the test half alone it is 597 merged and 154 repeated. Pull requests opened on one another share
files, so one file is counted several times; the share is what carries over. In 7 other pull
requests repeating leaves one file more than merging. The page's list of main's changes says 699 for
#523: that counts files that began to conflict, without taking off the few that stopped.

## The simpler rivals

- **git's own options** (whitespace, other diff methods, rename limits) and **small steps** (one
  commit of main at a time): none comes through.
- **mergiraf**, a merge driver, which is a program git calls to merge a file, here one that knows
  Python's syntax. In small steps 8 come through, or 7 when main is merged into
  the branch instead of the branch into main. The 4 that crossed #523 (#455 to #458) are all
  **broken**: git reports no conflict, and whole test files do not even load, because calls still
  pass by position what main takes by name. The other 4 (#615 to #617, #621) were behind ordinary
  changes only, and every test run on them passes.
- **Drivers working on words or on syntax** (wiggle, weave): 1 and 2 come
  through; in weave's #347 one test file does not load.
- **One fresh agent** was not measured: this session cannot start one. Its instructions are written.

## What it does not do

- Only #523 has a program. The older large rewrites (#220, #222, #223, #287, #297) have none; #297
  cost most of them, 161 files.
- It skips Python files that are test data (`dataset/`) and does not say so. #466 has one that breaks.
- It misses methods handed over without a call (`map(X.read, ...)`) and says nothing about them.
- No fresh reader has compared the results yet, only tests and a count of lost words
  (`lost_words.py`, nothing lost that matters).
- The numbers come from one rewrite and about two dozen families of one repository. A share in them
  is good to about 25 points either way.

**Left out for lack of time:** programs for the older rewrites, the fresh agent, the fresh reader, and
the slow tests of `packages/basstler` on every result, of `packages/stack` on #615 and #616.

## Recommendation

1. **Drop it as a feature.** About 1,600 lines would serve one rewrite that will not come again.
2. **Use it once** on the branches still behind #523 that you want to keep, before anybody rebuilds
   them by hand. Read the places it lists and run the tests.
3. **For the next rewrite:** the program first, in a pull request of its own; the rewrite in another
   that holds nothing made by hand; then the program on every open branch before the next merge.
4. **Do not use mergiraf across such a rewrite.** For ordinary changes it is worth a trial: one line
   of setup.

If you want point 3 as a command, it would be two pull requests of about 400 lines: stepping a
branch across one commit with any program that rewrites files (`branch_update.py` and its tests);
and letting `basstler code-rules fix` be that program.

## Data

Every number above is printed by `cost.py` from `data/`, except H4's, printed by
`reproduction.py`. What made each table, on a clone holding the sample's heads:

- `conflicts.tsv`: `conflicts.py`. `files_left.tsv`: `files_left.py`, before the repair.
- `replays.tsv`: `measure.py`, the first run (`frozen`) and the one after the repair (`repaired`).
- `tests.tsv`: `check_result.py`.
- `rivals.tsv`: `git merge-tree --write-tree` with each option or driver; "branch first" is
  `measure.py --merge-only` on the 21 pull requests mergiraf got furthest with.
- A driver is one that git's own configuration names, as mergiraf's page describes; with it set,
  the same scripts measure it. `mergiraf_files_left.tsv` was made so.
