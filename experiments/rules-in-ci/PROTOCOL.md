# The rule checks in CI: the protocol

Written and pushed before anything was built. The numbers under *Success* never change afterwards; every
departure is added under *Deviations*.

## Problem

About 17 rules of AGENTS.md have a checker, a script that finds code breaking the rule. The checkers run only in the
local commit hook. No GitHub workflow runs them, so a pull request made without the hook, or changed on GitHub, can
break a checked rule and still be green.

## Hypothesis

A check in CI (GitHub's automatic run on a pull request) that runs only the checkers that exist, and reports only what
the pull request adds, accuses almost nobody wrongly, names mostly things worth fixing, and is small and fast.

## Two forms

- **A, the changed lines.** `basstler code-rules check` as it is, told to look at the lines changed between a base and a head
  commit instead of the staged ones. Built with the fewest new lines possible.
- **B, the comparison.** The comparison of base and head from `experiment/debt-only-falls`, limited to rules that have
  a checker: a violation is reported when the base holds no counterpart of it.

Both start from the fix of the encoding checker (79062fb53 on that branch).

## Data

- **Building set**: pull requests up to #560.
- **Fresh set**: every pull request numbered 561 or above that was merged by 23 December 2026, 12:00 UTC, and changes a
  Python file. Left out are the landing pull requests, which only carry others: #597, #614 and #633. That leaves 40:
  561-569, 571, 572, 574-578, 581, 586-596, 606, 607, 609, 613, 622, 625-627, 629, 630.
- Head is `refs/pull/N/head`. Base is its merge base with main as main was just before it was merged. Only the numbers,
  titles, file counts and bases of these pull requests were looked at before this protocol; #591 and #630 were seen in part, since
  they change the encoding checker.
- **Rules**: those of each pull request's base, with this experiment's encoding fix and command added. The code
  the checkers import (a few read the installed package) is the pull request's own, as in a CI run.

## Success

1. **Wrong failures.** At most 5% of the fresh pull requests (2 of 40) are failed wrongly. Wrongly means: the rule as written in
   AGENTS.md is not broken by code this pull request adds or changes. Every report is read.
2. **Worth fixing.** At least half of the reports are worth fixing in the eyes of a fresh blind reader (an agent that gets the rule
   and the code, no opinion of ours), and a second blind reader agrees on at least 8 of 10. With fewer than 20 reports this is
   weak evidence, and only the counts are given.
3. **Compared.** A and B run on the same pull requests; every report only one of them makes is named.
4. **Speed.** The check itself takes under 60 seconds for the median pull request.
5. **Size.** Form A as a pull request is at most 200 added lines, workflow and tests included, encoding fix apart.

## How each number is read

- (1) is counted for A and B apart. One wrong report makes the pull request wrongly failed. A place that broke the rule before
  and whose lines the pull request changes counts as *changed code*, so reporting it is right; a place the pull request
  only moved, or whose own offending code it left alone, does not, so reporting it is wrong. The blind readers are also asked whether the rule is broken;
  where they and the author's reading differ, both counts are given.
- (2) is counted over the reports of A and B together, and for each form. The agreement is over all reports if there are at
  most 20, else over a random 20 (seed 561). A tie or an "unsure" counts as not worth fixing.
- (4) is the wall time of the command on this shared four-core machine with one process, the load written beside it. Installing
  the environment is not counted, but where the check would run is stated.
- (5) is the added lines `git diff --numstat` gives for what a pull request would hold, blank lines and docstrings included,
  the experiment's own folder excluded.

## What refutes it

Any number missed refutes that point for that form. The idea is refuted when both forms miss (1), or when (2) fails with 20 reports or
more. If no fresh pull request breaks a checked rule, the check is shown harmless but not useful, and the report says so.

## Deviations

Before the freeze, before any fresh pull request was checked:

- **Another start.** The encoding fix 79062fb53 was taken in and taken back. Two open branches are about to land and repair the same
  and more: #611 (8c881d4be) and #634 (43039df31, which holds #611 and skips files a checker cannot find anything in). 43039df31 is
  merged instead, and both forms run with its checkers. The size of (5) counts only what this experiment adds on top.
- **Which rules.** The text of every rule is the same in AGENTS.md at the base of all 40 fresh pull requests, on main and at 43039df31,
  so no report can break a rule that did not exist yet. The *checkers* are those of 43039df31, not of the base: they find more
  of what the same texts forbid.
- **Building set cut short.** Both forms were tried on 37 pull requests from #505 to #560, then building stopped to save usage. #523 (813 files)
  was stopped after ten minutes without an answer, so the workflow's step got a limit of two minutes.
- **Form B is run from its own branch**, with a script that switches off the rules without a checker: `measure/compare_commits.py`. Its
  comparison of about 2,500 lines is not copied here.
- **Where the forms run.** `measure/replay.py` gives each pull request a commit whose first parent is its base, as GitHub's merge commit has
  it, installs the pull request's own packages, takes the rules from this branch and runs the workflow's step word for word.

**Frozen at 8a9da2be9.** Every fresh pull request is checked with the code of that commit; `data/fresh.txt` lists them with base and head.

Noted after the freeze; the measured code did not change:

- **38, not 40.** The fresh pull requests were miscounted above; the list of numbers was right and holds 38. 5% of 38 is one pull
  request, not two.
- **No blind reader was asked**, since neither form reported anything on the fresh pull requests.
- **Added: planted violations.** Because every run was silent, `measure/planted.py` adds four lines that break a rule to eight fresh
  pull requests. Both forms found three of the four. It counts toward no success number. A line that breaks two rules is reported twice, and
  `measure/counts.py` counts places, not reports. The planted code keeps one ruff finding, a missing return type, as it was run.
- **A blind spot of the replay.** It takes the rules' own package from this branch, so form A cannot judge undocumented methods in that
  package. For #591, #593 and #630, which change it, the changed Python files were also checked whole with the pull request's own
  rules. One report came, on a line of #593's test file that #593 does not change.
- **Not done.** A run of form A over the pull requests still open was planned as an extra and refused by the permission system. It
  was dropped.
