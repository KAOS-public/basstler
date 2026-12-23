# A page that shows only the lines left to read

An independent judge corrected two claims of this report: see [JUDGE.md](JUDGE.md).

**In short:** all three success numbers are refuted. The page works, but on a typical pull
request it takes out almost nothing. I recommend dropping it.

## Problem

GitHub shows a pull request as files and lines. The reader has to find out alone which
functions changed, which only moved, and which lines still matter.

## Idea

One command compares every function, method, class and module value before and after. Each
is either *proven the same* (a program shows that its text changed but not what it does) or
*left to read*. The page shows only what is left: callers first, the helpers they use under
them, tests beside what they test. No language model decides anything.

## Try it

    basstler semantic-diff 540

It writes `semantic-diff.html` and `semantic-diff.json` into the current directory.

## Result

The tool was frozen at `db1b980bb` before it saw the pull requests kept aside for the test
(521 to 560). These are the frozen tool's numbers:

| success number | result | |
|---|---|---|
| 1. No planted change of behaviour called the same | 0 of my own 178, but **15 of 130** written by someone else | refuted |
| 2. At least 20% fewer changed Python lines to read, in the median | source **0.0%**, tests **1.5%** | refuted |
| 3. Under 60 seconds for each, same bytes twice | same bytes for all; 9 to 31 seconds, but **#523 takes 103 or more** | refuted |

**Planted changes** are small edits that change what a program does. All 15 misses are
imports whose order matters. After a repair the tool misses 0 of the 130, but the first
number stays the result. Of 129 harmless edits it proved 57. The judge's 8 functions moved to
a file where a name means something else were all left to read.

**Lines**, against git's diff without whitespace changes, over 32 pull requests:

| | median | range | all together |
|---|---|---|---|
| source (27) | 0.0% fewer | 118% more to 18% fewer | 14.3% **more** (4,164 for 3,643) |
| tests (31) | 1.5% fewer | 10% more to 50% fewer | 2.3% fewer (6,676 for 6,833) |

- *Why so little:* 83% of the lines left are new or removed code, which no proof can take
  out.
- *Why sometimes more:* a renamed function is shown whole, before and after; git shows only
  the lines that differ. Without that, the medians would still be 0.0% and 1.5%.
- *Size:* all 32 are under 1,500 changed lines. The one large pull request, #523 (39,418
  lines, not in the medians), gains nothing: 41,156 lines left.
- *Four more* landed in one batch without a merge commit of their own and were measured
  afterwards. With them the medians are 0.0% and 2.9%.

**Time:** the machine was never idle (load 8 to 13). About 82 of #523's 103 seconds are
computing, so a quiet machine would hardly bring it under 60.

**Two other ways of deciding** save 0.0% in both medians. The review triage's proofs miss 31
of 116 independent edits. Comparing compiled code misses 9 of 130, the same 9 that git's diff
without whitespace hides: a statement moved out of its block.

## Two questions, one answered

1. *How many lines do proofs remove?* Almost none.
2. *Do the order and the grouping help a reader?* **Not measured.** No reader tried the page.

## What it does not do

- It reads only Python, and no code outside the project.
- It does not see names or files put together while the program runs.
- It refuses many harmless moves (all 13 in the independent set).
- It proves arguments now given by name only for plain functions, not for methods or
  classes. #523 is full of those.
- The tests of `packages/code-catalogue`, which it stands on, are on another branch.

## Recommendation: drop it

About 9,000 lines of new code save a reader at most one or two lines in a hundred. Two small
pull requests are worth making from what was found:

1. **Close the review triage's holes** before its unmerged stack lands (seen at
   `7ef895b57`). It calls all 8 of the judge's moved functions the same, and all 15 imports
   whose order matters. The planted changes here can be its tests.
2. **Fix its crash** in `commit_tree.py`: `definition.split()[-1]` fails when the text found
   is empty (seen on `psf/black` #5161, whose 14 edits are therefore missing above).

If the order still seems promising, let readers compare this page with GitHub's first. An
order needs no proofs, so most of this code would not be needed.

*More numbers, and the script and result file behind each:* `STATE.md`.
