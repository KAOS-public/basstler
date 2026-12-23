# Which import changes may a reviewer skip?

An independent judge asked for small changes, which are made: see [JUDGE.md](JUDGE.md).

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
**two commits**: `482280e8e` for 1 and 4, and `2d349871a` after a second judge found more.

## Idea

> Compare which imports of a name stand above each place in the file that reads the name.

If they differ, a person reads the file. Unused imports may come and go, and sorting imports stays
free. A word inside a text counts as a reading, because `__all__ = ["name"]` and quoted type hints
are texts.

The second commit adds: an import in a `try` with handlers, or right above a docstring or a
`from __future__` line, is compared as written, whatever name it binds.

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

| Edits | main | `30df858f0` | + first commit | + second commit |
|---|---|---|---|---|
| seen in the file: the four above | 4 | 2 | 0 | **0** |
| seen in the file: planted in real projects, 9 | 9 | 0 | 0 | **0** |
| seen in the file: by an earlier experiment's judge, 7 | 5 | 1 | 0 | **0** |
| seen in the file: written here, 22 with the four | 22 | 19 | 1 | **1** |
| by a second judge, looking for holes in the first commit, 43 | 39 | 36 | 23 | **15** |
| seen elsewhere: the 6 planted ones an earlier experiment missed | 6 | 6 | 6 | 6 |
| seen elsewhere: by the earlier judge, 22 | 22 | 22 | 21 | 21 |

**Harmless edits still mechanical** (more is better).

| Edits | main | `30df858f0` | + first commit | + second commit |
|---|---|---|---|---|
| written before the fix, 32 | 32 | 32 | 24 | **24** |
| planted in real projects, 26 | 26 | 26 | 26 | 26 |

**Real changes of basstler: files sent back to the reviewer.**

| Measured on | mechanical on main | back by `30df858f0` | first commit | second commit |
|---|---|---|---|---|
| 139 merged pull requests, 400 to 633 without 523 | 17 of 1615 Python files | 0 | 0 | 0 |
| 1249 single commits, as 17 files are few | 929 of 10459 Python files | 0 | 0 | 0 |

The 929 say less than they seem to: 335 come from one commit without any import change, and imports
changed in only 206 (in 13 of the 17). Nothing came back, so there was nothing to read by hand. A
small test commit with two harmful edits did come back as it should.

The numbers fixed in `PROTOCOL.md`:

1. **No harm seen in the file is mechanical: met only for the edits the protocol names**: the four,
   the 9 planted and the judge's 7. As a general sentence it is **false**: 15 of the second judge's
   43 are left, and one written here, an unused import removed from an `__init__.py`.
2. **No harmless edit sent to review unless named as a price: refuted.** 8 of 32 are sent to review,
   and seven of these eight prices were named only after measuring. The first was foreseen:
   - an import moved from below a function that uses it to above it;
   - an import moved from inside a function to the top, or repeated there and removed (two);
   - an import moved into, or out of, a block only type checkers read (two);
   - an unused import removed whose name is also a word in a text, a key or a parameter (three).

   The second judge's own 24 harmless edits: 13 are sent to review, the same with either commit. How
   many of them main also sends was not measured.
3. **At most 5% of today's mechanical files sent back: met, 0 of 17.**
4. **At most 200 added lines: met by the first commit, 198.** The second, asked for later with a
   limit of about 100, adds 107.

## What it does not promise

It is a filter, not a proof. The second judge's 15 that stay mechanical:

- an import moved past `return`, `break` or `continue` (4; `raise` is the same). Closing them was
  tried and worked, but went over the line limit, and would send sorted imports below an early
  `return` to review;
- an import in a class body read as an attribute of the class (3);
- an import that was the only one loading a part of a package (3), or that names a module that does
  not exist (1);
- an import whose module needs `sys.path` or `os.environ` set first (2);
- a name only a doctest reads (1), or only code run when an object is deleted (1).

Also not promised:

- Harm seen elsewhere: a module that registers itself or prints when imported may load earlier,
  later or never; another file may use a name this one no longer imports.
- Names used through `globals()`, `exec` or a text put together while running.
- The same low cost in other projects: the real changes are all basstler's own.

A milder form, where a function finds every import of the file because it runs later, sends one
harmless edit less to review (25 of 32 stay) but leaves 4 of the 22 harms instead of 1, so it was not
taken. Variant B, which also looks into the imported modules, was **not measured**: the check gets
one file only.

## Recommendation

Take it, as a filter that catches the ordinary cases. The one small pull request holds the two
commits of `claude/star-import-order` with `482280e8e` and `2d349871a` on top: the rule in
`python_source.py`, eleven samples with their tests, and `docs/review-triage.md`, which no longer
says *proven* but what is compared, with examples of what is not seen. It is a patch release. The
commits do not apply as they are to the unmerged branch at `7ef895b57`.

`RECOMPUTE.md` says how to get every number again.
