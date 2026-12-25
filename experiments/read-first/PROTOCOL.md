# Which changed functions should a reviewer read first?

Written and pushed before anything was looked at in the history of repairs. Later changes are listed
under *Deviations*, with the time they were made.

## Question

A reviewer has little time. Can a program say which changed functions of a pull request to read first, so
that the mistakes sit in what is read? No reader takes part: history knows where mistakes were, because a
later pull request repaired them. The changed functions of each merged pull request are put in an order
from facts known at its merge, and we count how early the functions stand that were repaired later.

## The three fixed numbers

1. Reading in the best order (one of e, f, g, h, chosen on the older half) until 30% of the changed lines
   of each pull request are read reaches at least 60% of the later repaired functions of the newer half.
2. That is at least 15 percentage points more than the best of a, b, c, d on the same half, and the 95%
   interval of the difference (drawing whole pull requests again) lies above 0.
3. It is no worse than chance in either third of the pull requests by size: small, middle, large.

All met: worth a next step, a list "read these first" in front of a review, tried with readers. Number 1
or 2 missed: closed, with the reason. Only the interval of number 2 fails: "uncertain", not "refuted".

**Stop rule.** Under 40 repaired functions, or under 25 different pull requests that wrote them: stop,
history is too thin, and that is the result.

## Which pull requests

- The first-parent merges named "Merge pull request #N" up to `91e7c74b5` and after `d004397e4`, the
  merge with which basstler became a repository of its own (numbers started again there). A batch that
  merges several pull requests at once is one pull request here, as main sees it.
- A pull request's change is `merge^1..merge`, renames found by git (`-M`).
- *Ranked functions*: Python functions and methods the change adds or alters, as they stand after the
  merge. A function inside a function belongs to the outer one. Left out: tests (any path with a part
  `tests`, `test_support` or `experiments`, or a file named `test_*` or `conftest.py`), functions the change
  removes (they can no longer be repaired), and functions moved without a change (the same text stood in
  one of the changed files before).
- *Changed lines* of a function: the lines the change adds in it plus the lines it takes away in it. The sum
  over the ranked functions is the size of the pull request. Lines outside such functions do not count.
- A pull request with fewer than two ranked functions has nothing to put in order and is left out of the
  measurement (their number is reported, with the result when they are kept).

## Truth: which functions were repaired

- *Candidate*: a merged pull request of the list whose title, branch name or commit messages hold one of
  the words fix, bug, repair, wrong, crash (also in their usual endings; "fixture" and "prefix" are other
  words), or whose label holds "bug".
- For every line a candidate takes away or replaces in a function that is not a test, `git blame -w -M -C`
  on the state before it says which commit wrote the line, and so which earlier pull request brought it.
  Lines without a letter or digit are ignored. A line written before the list starts is not counted.
- A *case* is one candidate, one function and one earlier pull request that wrote some of its lines.
- Two fresh readers (language model opus, no tools, each case order drawn anew) see the candidate's title
  and description and the function's change, with the earlier pull request's lines marked. They
  answer: were the marked lines wrong when they were written, or did only the wish change? Only what both
  call wrong counts. How often they agree is reported.
- The case is tied to the function of the earlier pull request by the file and name the line had in the
  commit that wrote it; when the function has another file by the merge, by its name if only one ranked
  function has it. What cannot be tied is dropped and counted.
- A function repaired several times counts once.

## Split

The pull requests that change at least one ranked function, in order of merging, are cut in the middle.
Rankings are chosen on the older half only. The newer half is measured once, after the rankings are frozen
in a pushed commit.

**Too young.** On the older half we take, for each repaired function, how many pull requests were merged
from the one that wrote it to its first repair. The median of these is the cut: a pull request of
the newer half with fewer merges after it than that is left out.

## Rankings

All from facts at the merge. Equal places are settled by the order of the diff, in every ranking.

- (a) *diff*: as the diff shows them, by path and then by line.
- (b) *chance*: the average of 1,000 shuffles of each pull request.
- (c) *smallest*: fewest lines of the whole function first.
- (d) *largest*: most lines of the whole function first.
- (e) *complex*: highest cyclomatic complexity first (1 plus each branch, loop, `except`, `case`, condition of a
  comprehension, `if` expression, and each further part of `and`/`or`).
- (f) *untested*: first the functions that none of the tests the pull request adds or changes names, or
  reaches by name: from the names in those tests through every function or class of the repository so named,
  and the names in those, on and on.
- (g) *repaired files*: first the functions whose file was changed most often by earlier candidates, counted
  by the words alone and followed through renames.
- (h) *combination*, one of these four, chosen on the older half:
  complexity and file repairs (average of the places in e and g); complexity, file repairs and untested
  (average of the places in e, f and g); complexity per changed line; new functions first, then complexity.

## Measure

A reader reads the ranked functions in order until 30% of the changed lines of the pull request are read.
A repaired function counts by the share of its changed lines read so far: 1 when read wholly, 0.4 when the
time ends 40% into it. So a long function is no free hit, and chance is close to 30% whatever the sizes
are. The number of a ranking is the sum of these shares over the number of repaired functions. As a second
view the report gives the number when only wholly read functions count.

95% intervals: 10,000 draws of whole pull requests with a repaired function, 2.5% to 97.5%. Which of a to d is
best is settled on the real data, not again in each draw. Thirds by size: the measured pull requests with a
repaired function, in order of size, cut into three equal parts; a third is worse than chance when its number is
below that of (b).

## Controls, stored before the real measurement

1. A made-up history in which the repaired function always stands last in the diff and is the most complex:
   (e) must give 100% and (a) close to 0.
2. The truth labels are swapped at random within each pull request, 1,000 times: every ranking must fall to
   chance. A label is drawn in two ways. *By line* (a long function is drawn more often, as many
   lines hold more mistakes): here chance is exactly 30% for any order, so every ranking must give 30%.
   *By function* (each equally often): here an order that uses size cannot fall to 30%, because more short
   functions than long ones fit into 30% of the lines. That is arithmetic, not knowledge, and the
   distance is reported.

## Deviations

- Before any repair was looked at: a line that the candidate takes away but adds again with the same text
  elsewhere outside tests was moved, not repaired, and is ignored.
- Before any repair was looked at: a class counts as reached by the tests when its name is; then its methods with
  two underscores on both sides (such as `__init__`), which nobody calls by name, count as reached too.
- Before any repair was looked at: the limit of 800 lines of scripts is counted without blank lines and
  docstrings (about 740 so); this project asks for a docstring on every field, and with them there are
  about 1,100 lines.
- Before any repair was looked at: a `ruff.toml` in this folder gives its test file the exemption from
  `S101` (no `assert`) that the project gives its other tests, which the project's own file grants by folder.
- While the readers answered: the cases were read in 83 parts, 42 by the first reader and 41 by the second, each
  part by a model of its own. One answer lacked a case, and up to three could not be parsed; a fresh model
  answered those parts again. Which ones is not recorded, because an 84th part without any case, made
  by a slip in `truth.py`, also gave answers that could not be parsed. It was asked again and again until it
  was stopped after the report. No verdict comes from it; the slip is repaired.
- After the older half, before the newer: the report also gives what somebody who knows every mistake would
  reach in the same time, to show how far any order could get. It is no ranking and decides nothing.

## Frozen on the older half, before the newer half was measured

- Older half: 72 pull requests with 163 repaired functions (`results/older.json`).
- (h) is *new functions first, then complexity* (35.2%; the other three 30.7% to 32.3%).
- The best of e (33.3%), f (27.1%), g (32.7%) and h (35.2%) is **h**. It is the ranking the three numbers are
  measured on. Chance is 30.0% there, so nothing on the older half promises 60%.
- Too young: fewer than 117 later merges (`merges that make a pull request old enough`).
- No ranking, word list or fact is changed after this commit.

## Deviations after the newer half was measured

- The cut for too young pull requests left only 10 pull requests with 21 repaired functions. The decision
  stands on them, as fixed. Because so few can mislead, the newer half was counted once more with the
  pull requests that had been left out (`results/newer-uncut.json`), with the same frozen order. It
  was not planned, and it decides nothing.
