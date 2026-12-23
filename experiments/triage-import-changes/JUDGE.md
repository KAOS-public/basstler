# Import changes a reviewer may skip: what an independent judge found

The judge did not build the experiment. It read the code at `f43d48d97` and wrote 43 harmful and 24 harmless
edits of its own, each run before and after, on 23 December 2026.

**Verdict: good to land after small changes.** They were made afterwards, in `2d349871a`.

| Claim | Judge |
| --- | --- |
| A mechanical import change leaves every use of a name with the same imports | **Too broad.** 23 of the 43 harmful edits were still called mechanical. |
| No harmless edit goes to review unless named as a price | **Refuted.** Seven of the eight prices were named after measuring. 13 of the judge's 24 go to review, which it finds acceptable. |
| 0 of 929 files sent back | Holds as a cost, not as safety. 335 of the files come from one commit without import changes. In 340 newer commits, 0 of 118 came back. |
| The check sees a used import that is removed | Holds: all 106 such removals the judge planted went to review, none of them before this commit. |
| 198 added lines, tests pass | Holds. |

## What was changed because of it

Added in `2d349871a`, 107 lines, checked again by the orchestrator, not by a second judge:

- An import changed in a `try` with handlers, or moved above a docstring or `from __future__`, goes to review.
  Of the 43 harmful edits, 15 are still called mechanical; on main it was 39.
- The documentation says what is compared and gives examples of what is not seen. It promises no proof.

## Still called mechanical

An import moved past `return`, `break`, `continue` or `raise` (4); one in a class body, read as an attribute
(3); a package's part whose only loader is removed (3); one that needs `sys.path` or `os.environ` set
first (2); a module that does not exist (1); one that only a doctest reads (1); one that only `__del__` reads
(1).

**Not checked by the judge:** the numbers of the planted projects, the 139 pull requests, other projects'
history, the full test suite.
