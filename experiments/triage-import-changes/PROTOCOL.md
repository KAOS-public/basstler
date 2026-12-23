# Which import changes may a reviewer skip: protocol

Written and pushed before the fix. Every number below is fixed here.

## Words

- **Mechanical**: what `basstler review-triage` calls a changed file a reviewer need not read.
  `mark-viewed` then marks it *Viewed* on GitHub.
- **One file shows it**: the changed file alone, before and after, is enough to see that the
  change can alter what the program does.
- **Only other files show it**: the changed file looks harmless; the harm is in what the
  imported modules, or files importing this one, do.

## Problem

The documentation calls a mechanical change *proven*. For imports it is not. The triage compares
them without looking at whether a name is still used, or where the import stands. On main these
four come back as mechanical:

1. an import removed while the file still uses the name;
2. `from one import v` and `from two import v` swapped, which changes what `v` is;
3. `from one import *` swapped with `from two import v`;
4. an import moved below the line that uses it.

## Change of base

The first plan was to fix all four on main. Part of the fix exists already: commit `30df858f0` on
the branch `claude/star-import-order` closes 2 and 3 and leaves 1 and 4. So this branch starts
from `30df858f0`, adds **one commit** that closes only what is left open, and measures three
states: **main** (`14d07201b`, which compares imports just as the branch's start did), **the
branch** (`30df858f0`), and **the branch with the commit**. The success numbers did not change;
"at most 200 added lines" counts only the one commit.

## Hypothesis

One rule is enough: *every place in the file that uses a name still finds the same imports of
that name above it.* An import nobody in the file uses may come and go, and imports may be sorted
freely, because no use sees a difference.

Decided from the one file (**A**). Two ways to read "above it" for a name used inside a function:

- **A-order**: as everywhere else, the imports above the use. Moving an import from below a
  function that uses it to the top is then sent to review, although it is nearly always harmless.
- **A-late**: all imports of the file, because a function runs later. An import moved below a
  *call* of that function then stays mechanical, although it breaks.

**B** is A, and swapped imports of the project's own modules also go to review when one of the
modules does more than define things when it is imported. B needs the other files, which the
triage does not hand to this check. It is only measured by a script here, never built into the
triage.

A is preferred when B gains little.

## Success numbers

1. **Nothing harmful that one file shows is mechanical.**
   - None of the four cases above.
   - Of the 15 import edits planted in real projects that the semantic diff page experiment missed
     (9 swap one name's two imports: one file shows it; 6 swap two modules that both register
     themselves somewhere: only other files show it), and of the judge's import cases (`cases/judge-*.txt`: 7 one
     file shows, 22 only other files show): the number still called mechanical, for each state and
     variant, in those two groups. The first group must be **0**.
   - 22 further cases of my own in `cases/one-file-shows-it.txt`, the four among them, are
     reported the same way.
2. **No harmless edit is newly sent to review, unless it is named as a price.** The 32 edits in
   `cases/harmless.txt` were written before the fix. The 26 harmless import edits planted in real
   projects are run too.
3. **At most 5% of the Python files called mechanical today are sent to review by the fix**, on
   all merged pull requests from 400 to 633 without 523. Every file sent back is read by hand, up
   to 40: how many could really change behaviour?
4. **At most 200 added lines** in the one commit, tests included, this directory not.

Each is reported as met or refuted. One edit too many, one line too many, or a planted harm that
one file shows and that is still mechanical refutes its number.

## Choosing

A-order or A-late: the one that leaves fewer one-file harms; at a tie, the one that sends fewer
files back; at a tie, the smaller one. B is recommended only if it closes at least half of the
harms only other files show *and* number 3 still holds.

## Known before measuring

- No rule on one file can close "only other files show it".
- The planted edits were made in projects that are not kept here. The edits are at
  `072d34c25:experiments/harmless_edits/data/planted_edits.json`; `REPORT.md` says how to run them.
