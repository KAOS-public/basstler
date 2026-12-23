# Which import changes may a reviewer skip?

## Problem

`basstler review-triage` sorts the files of a pull request. A file it calls **mechanical** need
not be read, and `mark-viewed` ticks it off on GitHub. The documentation called such changes
*proven*. For imports they are not. On main these four are mechanical, though each can break or
change the program:

1. an import is removed while the file still uses its name;
2. `from one import v` and `from two import v` are swapped, so `v` becomes the other one;
3. the same with `from one import *`;
4. an import is moved below the line that uses it.

The branch `claude/star-import-order` (`30df858f0`) already closes 2 and 3. This experiment adds
**one commit, `482280e8e`**, for 1 and 4.

## Idea

> Every place in the file that uses a name must still find the same imports of that name above it.

If not, a person reads the file. Unused imports may come and go, and sorting imports stays free.
A word inside a text counts as a use, because `__all__ = ["name"]` and quoted type hints are texts.

## Try it

```
git switch experiment/triage-import-changes && uv sync
.venv/bin/python experiments/triage-import-changes/measure_cases.py
```

It lists the harmful edits still called mechanical and the harmless ones sent to review.

## Result

**Harmful edits still mechanical** (fewer is better). *Seen in the file*: the changed file is enough
to see the harm. *Seen elsewhere*: the harm sits in the imported modules, or in files that import
this one.

| Edits | main | `30df858f0` | with the commit |
|---|---|---|---|
| seen in the file: the four above | 4 | 2 | **0** |
| seen in the file: planted in real projects, 9 | 9 | 0 | **0** |
| seen in the file: by an earlier experiment's judge, 7 | 5 | 1 | **0** |
| seen in the file: written here, 22 with the four | 22 | 19 | **1** |
| seen elsewhere: the 6 planted ones an earlier experiment missed | 6 | 6 | 6 |
| seen elsewhere: by the judge, 22 | 22 | 22 | 21 |

**Harmless edits still mechanical** (more is better).

| Edits | main | `30df858f0` | with the commit |
|---|---|---|---|
| written before the fix, 32 | 32 | 32 | **24** |
| planted in real projects, 26 | 26 | 26 | 26 |

**Real changes of basstler: files sent back to the reviewer.**

| Measured on | mechanical on main | back by `30df858f0` | back by the commit |
|---|---|---|---|
| 139 merged pull requests, 400 to 633 without 523 | 17 of 1615 Python files | 0 | 0 |
| 1249 single commits, as 17 files are few | 929 of 10459 Python files | 0 | 0 |

Imports changed in 13 of the 17 files and 206 of the 929. Nothing came back, so there was nothing
to read by hand. A small test commit with two harmful edits did come back as it should.

The numbers fixed in `PROTOCOL.md`:

1. **No harm seen in the file is mechanical: met** for the four, the 9 planted and the judge's 7.
   Counting the cases written here, **refuted by one**: an unused import removed from an
   `__init__.py`, which exists for other files. The check is not told the file's name.
2. **No harmless edit sent to review unless named as a price: met, but with eight prices** of 32.
   Only the first was foreseen; the others were named after measuring:
   - an import moved from below a function that uses it to above it;
   - an import moved from inside a function to the top, or repeated there and removed (two);
   - an import moved into, or out of, a block only type checkers read (two);
   - an unused import removed whose name is also a word in a text, a key or a parameter (three).
3. **At most 5% of today's mechanical files sent back: met, 0 of 17.**
4. **At most 200 added lines: met, 198**, tests and documentation included.

## What it does not promise

- Harm seen elsewhere: a module that registers itself or prints when imported may load earlier,
  later or never; another file may use a name this one no longer imports.
- Names used through `globals()`, `exec` or a text put together while running.
- The same low cost in other projects: the real changes are all basstler's own.

A milder form, where a function finds every import of the file because it runs later, sends one
harmless edit less to review (25 of 32 stay) but leaves 4 of the 22 harms instead of 1, so it was not
taken. Variant B, which also looks into the imported modules, was **not measured**: the check gets
one file only.

## Recommendation

Take it. The one small pull request holds the two commits of `claude/star-import-order` with
`482280e8e` on top: the rule in `python_source.py`, eight samples with their tests, and
`docs/review-triage.md`, which no longer says *proven* and names the harms that stay unseen. It is a
patch release. The commit does not apply as it is to the unmerged branch at `7ef895b57`.

`RECOMPUTE.md` says how to get every number again.
