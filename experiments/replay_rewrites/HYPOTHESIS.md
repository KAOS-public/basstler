# Replaying rewrites: the hypothesis

Written 23 December 2026, before anything was built and before any open pull request was merged,
by hand or by program, for this experiment. This file is not edited afterwards; dated notes are only
added at its end.

## The problem

Many open pull requests conflict with `main`. Some of these conflicts are nobody's disagreement:
`main` was rewritten as a whole, for example when #523 made every method keyword-only in 813 files
on 22 December, and each open branch still holds the old spelling. Somebody is then asked to rebuild
or drop work that only needs the same mechanical edit.

Known before this was written, from an earlier reading and not from this experiment: #455 and #496
merged cleanly just before #523 and conflict in three files each just after it.

## The idea

Step a branch *across* a rewrite instead of merging into its result:

1. merge the branch with `main` as it was just before the rewrite;
2. run the same rewrite on the merged files;
3. record the outcome as the merge with the rewrite commit;
4. go on to the next rewrite, and at last to `main`.

A program will hardly repeat a rewrite perfectly. So step 2 and 3 are one three-way merge per file:
the base is *the program run on main before the rewrite*, our side is *the program run on the merged
branch*, their side is *main after the rewrite*. Where the program repeats the rewrite exactly, base
and their side are equal and nothing can conflict. Where it does not, only the lines it missed can.

## Words used

- **Family**: the open pull requests connected by "opened on the branch of", whatever their number.
  Its **root** is the one opened on `main`. A stacked pull request is merged as its branch stands,
  with its parents' commits in it, so the members of a family are not independent.
- **Rewrite**: a first-parent commit of `main` that changes 100 files or more.
- **Conflicts today**: `git merge` with default settings of the pull request's head and `main` at
  14d07201b leaves at least one file unmerged.
- **Comes through**: the method ends at `main` with no file unmerged and nothing decided by hand.
- **Wrong**: it came through, and (1) a test of a package the branch touches fails that neither the
  branch alone nor `main` alone fails, or (2) something the branch added, or `main` added, is missing
  from the result in its rewritten form without the other side having removed it, or (3) a Python
  file no longer parses, or (4) a fresh reader who compares the branch's change with the result finds
  something lost or altered.
- **Hand-made decision**: any choice made for one pull request or one file of one pull request. The
  rewrites' programs are written once, against `main` only, and may not name a pull request.

## What is measured, on what

The open pull requests of 23 December 2026, 11:30 UTC (`data/open_pull_requests.tsv`), and `main` at
14d07201b. 454, 477, 480, 486, 500 and 543 are handled elsewhere: they are counted under "conflicts
today" and nowhere else. Members of 486's family that stand on it stay in.

The families with at least one pull request that conflicts today are sorted by the number of their
root. The 1st, 3rd, 5th and so on are the **settling half**, the others the **test half**. The method
and the programs are settled on the first, committed, and then run **once** on the second. If a
fault of the tool itself (it stops, it writes nonsense) shows only there, the first result is
reported first and the repaired one beside it, named so.

## The hypotheses, with the numbers that count as success

All on the test half; the settling half and both together are reported beside it.

| | Claim | Success |
|---|---|---|
| H0 | Rewrites cause most of the conflicts | for more than half of the pull requests that conflict today, the first commit of `main` they conflict with is a rewrite |
| H1 | Many come through | at least 40 % of the conflicting pull requests, **and** at least 40 % of the families in the sense that every conflicting member comes through |
| H2 | None is wrong | 0 wrong among all that came through; the fresh reader looks at 10, or at all if fewer |
| H3 | The list of rewrites earns its keep | at least twice as many come through and are not wrong as with the best rival that needs no list of rewrites |
| H4 | A rewrite can be repeated by a small program | for every rewrite that gets a program, the program run on the rewrite's parent reproduces at least 60 % of the Python files it changed exactly |

## The rivals, run on the same pull requests

1. `git merge` with default settings (none comes through, by definition of the sample);
2. `git merge` with `-X ignore-all-space`, with each other diff algorithm (minimal, patience,
   histogram), and with a rename limit so high that no rename is missed and rename thresholds of
   30 % and 70 %: each alone, and "any of them";
3. smaller steps: merging each first-parent commit of `main` since the merge base in order, with
   default settings;
4. a merge driver that knows Python's syntax: mergiraf, from crates.io;
5. a merge driver that works on words instead of lines;
6. the best of 4 and 5 taken in the smaller steps of 3;
7. one fresh agent told only "bring this branch up to date with main", on 3 pull requests of the
   test half, with its tokens and minutes.

A rival's results are held to the same checks for "wrong" as the method's. If 4, 5 or 6 comes through
at least as often without more wrong results, **that** is the recommendation, whatever H1 says: a
merge driver is one line of setup and needs no list.

## What would refute the idea

- H1 below 40 % on either count: most conflicts are real disagreements, or the rewrites cannot be
  repeated.
- One wrong result in H2 that the tool reported as fine: it cannot be used without reading every
  result, which is most of the work it wants to save.
- H3 below twice: the list and the programs are not worth keeping up; a merge driver is.

## Also reported, without a threshold

For each first-parent commit of `main` since the oldest merge base: the pull requests that merged
cleanly just before it and conflict just after it. That is what each rewrite cost the open work.

## How sure this can be

The conflicting pull requests are a few dozen in perhaps 15 to 25 families, and one person's
repository with one way of rewriting. A share measured on half of the families is known to about
plus or minus 25 points. It says nothing about other repositories.

## Dated notes

**23 December, 12:20 UTC, before any replay was run on a pull request.** What main's commits cost
and the rivals 1 to 6 were measured on all conflicting pull requests at once, so the places where
the test half stops were seen before the method was settled. They already decide two hypotheses:

- H0 is refuted. Of the 82 pull requests that conflict, 19 conflict first with a rewrite, and all
  19 with #523. The older rewrites of 100 files and more were each the first to conflict with none.
- H1 cannot be reached by replaying alone: every other pull request already conflicts with an
  ordinary commit, which nothing can repeat. At most 11 of the 62 of the test half can come through.

What is still open, and is tested as planned: whether replaying #523 brings those 19 across it, how
far they then get, whether the results are right, and whether a merge driver does the same. Time is
short, so only #523 gets a program; the older rewrites get none.

**23 December, 12:45 UTC, the method is frozen, before it ran on the test half.** Settled on 455 to
462 and 496, the nine of the settling half: the replay of #523 is run with git's own line merge and,
beside it, with mergiraf as the merge driver for every merge. On the nine, the line merge brings 1
through (496) and mergiraf 4 (455, 456, 457, 496); mergiraf in small steps without any replay also
brings 4 through (455 to 458). In the test half only 347 and 464 to 473 reach #523 and lack it, so
only they are run; for every other pull request the replay makes the same merges as the small steps.

**23 December, 13:05 UTC, what came of it.** The times of the two notes above are wrong; the commits
that added them have the right ones, about 12:14 and 12:18 UTC.

- H0 to H4 are all refuted; `REPORT.md` has each number beside the one written here.
- The first run gave #456 and #457 a wrong argument name (`model.PlanManifest`), and the program
  stopped with an error on calls such as `f(a, *rest)`. Both were repaired *after* that run, each with
  a test. H2 is judged on the first run; the run after the repair is reported beside it.
- How many files repeating #523 spares was not among the hypotheses. It was measured afterwards,
  because whole pull requests hardly ever come through, and is to be read as a finding to test again.

**23 December, 14:09 UTC, corrected after a judge, a fresh reader and a fresh agent.** The report's
advice is turned round: the program is not to be used once either, and mergiraf is not worth a trial.

- The 690 files left as 172 were measured by stepping straight to #523. The command goes through
  main's earlier commits first and reaches #523 in 19 of the 64 pull requests: 106 files, 21 left. For
  the other 45, 584 and 151, somebody must first resolve every earlier conflict.
- A file spared a conflict is not a finished one: in #487, #301 and #495 the program lists places it
  was not sure of in 6 of 11, 6 of 12 and 6 of 16 of them.
- mergiraf's #617 was counted as good because the hook tests had not been run on it. One of main's
  fails there: both sides had added the same check, and the result keeps both.
- The rival left open above, a fresh agent, brought #464 up to date in 18 minutes with the tests run on
  it passing. The program stops there. A second one, on #383, is still running.

**23 December, 14:31 UTC, the second agent.** With a smaller model it brought #383 up to date with the
same main in 34 minutes: 5 files resolved by hand, and 4 more edited that had no conflict. The tests of
`github` and `stack` pass; those of `packages/basstler` were cut off at about a quarter without a
failure. Two of two is not a rate, and no fresh reader has read either result.
Added at 14:32 UTC: the tests of `reviews`, `notes`, `plan` and `hub` pass on #383 as well. The rest of
`packages/basstler` is still unchecked there.
