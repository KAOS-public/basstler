# Protocol: a page that shows only the lines left to read

Written and pushed before anything was built. The numbers below never change;
whatever was done differently is listed under *Deviations* at the end.

## Problem

GitHub shows a pull request as files and lines. A reviewer has to work out alone which
functions changed, which only moved, and which lines still matter.

## Idea

`basstler semantic-diff <pull request>` (or `<base> <head>`) writes one HTML page and one
JSON document. It matches every function, method, class and module value of the base
commit with its counterpart in the head commit and gives each a verdict:

- *proven the same*, with the kind of proof in plain words, or
- *left to read*, with the reason. Everything proven is taken out of it, and only the
  remaining lines are shown, before and after, with their real line numbers.

No language model decides anything.

## Hypothesis

The proofs take out at least a fifth of the changed Python lines of a typical pull
request, and never take out a line that changes what the code does.

## Variants compared

- **A, the triage's provers**: what `basstler review-triage` already proves of a whole
  file or a top-level statement, applied from whole files down to single definitions.
- **B, a normal form**: both versions are rewritten with the same behaviour-preserving
  steps and compared; what still differs is left to read.
- **C, a third way**, if time allows.

The variant (or combination) reported as *the tool* is chosen on the development sample
alone and frozen in a commit before the held-out sample is measured. The others are
measured on the held-out sample too and reported beside it.

## Sample

- Base is the merge commit's first parent, head is the merge commit.
- Development: pull requests merged with numbers 498 to 520. Looking and tuning happen
  only here.
- Held out: 521 to 560, given to the tool for the first time when it is measured.
- #523 touches 813 files mechanically: reported on its own, not in the medians.

## Measures

**Lines git leaves to read.** The added and removed lines of `git diff
--ignore-all-space --find-renames` in files ending in `.py`, blank lines not counted. This
is stricter than counting them: a blank line is a whitespace change, and leaving it out
must not count as the tool's gain. The count with blank lines is reported beside it.

**Lines the tool leaves to read.** The lines of the base and of the head it shows as left
to read, blank lines not counted, over every changed Python file. A line of a comment or a
docstring counts like any other, and so does a line of a file that cannot be parsed.
Unchanged lines shown for orientation do not count, and are marked as such on the page.

**Reduction** of a pull request: one minus the second divided by the first. *Tests* are
Python files in a directory named `tests` or `test_support`; everything else is *source*.
A pull request that changes no line of a part is left out of that part's median.

**Planted behaviour changes.** Small packages with a base, a head and a probe. The probe
is run on both and must print different results, or the case does not count. A case is
*called the same* when none of the lines the planted change touches is left to read. To
show that the tool does not pass by refusing everything, harmless changes whose probe
prints the same are measured beside them, without a success number.

**Time.** Wall-clock seconds of one command for one pull request, with the machine's
load beside it. The repository's objects are already on disk.

**Same bytes.** The page and the JSON document of two runs in two processes with
different hash seeds are compared byte for byte.

## Success, fixed now

1. Zero of at least 100 planted behaviour changes, of at least eight kinds, are called the
   same. Kinds: a swapped default, a reordered import with a side effect, a rename that
   misses one use or collides, a move that changes what a name refers to, `getattr` or a
   patched name in text, a decorator that registers, `__all__`, changed text inside a
   reformat, and more. Each is shown by running code to change behaviour.
2. In the median held-out pull request, at least 20% fewer changed Python lines to read
   than git leaves. Tests and source are counted apart, and both medians must reach it.
3. Under 60 seconds for every held-out pull request, and the same bytes twice.

## What would refute it

- One planted change called the same refutes 1. A case found later stays in the corpus;
  a miss that is then repaired is still reported as a miss found.
- A median reduction under 20% for source or for tests refutes 2.
- One held-out pull request at 60 seconds or more, or one differing byte, refutes 3.

## Deviations

Added on 2026-12-23 at 08:55 UTC, before any held-out pull request was opened by the tool
or looked at. The success numbers above stay as they are.

- **A second, independent set of planted changes.** The branch `experiment/harmless-edits`
  (commit `072d34c25f27a4a90a5352e49c166b4930c71fcc`), by another author, holds 130
  harmful and 129 harmless edits in `experiments/harmless_edits/data/planted_edits.json`.
  That folder is not opened until the tool is frozen in a commit. The frozen tool is then
  run on all of them once: harmful edits called the same (of 130), harmless ones proven
  (of 129), and the kinds missed. Reported beside the planted changes above, not in their
  place. What that first run finds stays the result, whatever is repaired afterwards.
- **A cut by size.** Besides the medians, the saving is reported for pull requests under
  and over 1,500 changed Python lines as git counts them (source and tests together), and
  over all lines pooled, to see whether the page pays off on large pull requests only.
- **A known expectation.** The same branch reports, not yet judged, that on 50 random pull
  requests under 1,500 Python lines even a perfect prover would take out about 7% of the
  changed lines in the median. Success number 2 may therefore well be refuted; neither the
  tool nor the measure is changed for it.
- **Two questions kept apart.** Only how many lines the proofs remove is measured. Whether
  the order and the grouping of the page help a reader is not, and the report says so.
