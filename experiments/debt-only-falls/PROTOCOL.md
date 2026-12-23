# Debt that only falls: the protocol

Written and pushed before anything was built. The numbers under *Success* never change afterwards; every
departure is added under *Deviations*.

## Problem

AGENTS.md holds over a hundred rules and about 17 have a checker. One reason a rule stays without one: the code
already breaks it in many places, so turning a checker on means fixing the whole repository first. AGENTS.md says
what should happen instead: existing code that breaks a rule stays, and a change that modifies a function or class
brings that function or class in line. People keep that by reading.

## Hypothesis

A gate that looks only at what a pull request does to the *debt* (the places that break a rule) can keep such a
rule without a clean-up first: the debt may stay or fall, never rise. It names only what the pull request added,
what it names is worth fixing there, and it needs no file in the repository that pull requests fight over.

## Three forms

- **A, a baseline file.** One count per rule and package. A count above it fails; a lower one must be written into the
  file in the same change, else that fails too.
- **B, no file.** The violations of base and head are matched by the definition they sit in (its qualified name, and
  what the code says, never the line number). What is left over in head was added.
- **C, B and the touched definitions.** Also lists every violation left in a function or class the change modified. Counted
  twice: as advice (printed, never fails) and as a gate (fails).

## Rules used

The checkers of `packages/rules` as they are; ruff rules that `pyproject.toml` leaves off and that fire on main;
and five AGENTS.md rules a few lines of syntax tree reading decide: no try-except, no `getattr`, dataclasses are
frozen, a file is divided by `# %%` headers, a method stays under a set complexity. Which ruff rules, and the exact edges of
the five, are settled on the tuning set only.

## Data

- A merged pull request is replayed as a merge commit on main's first-parent history: base is its first parent, head the
  merge commit.
- **Tuning set**: pull requests numbered below 498. Only these are looked at while building.
- **Held-out set**: 498 to 560. The tool sees them for the first time when the final measurement runs, and is not
  changed afterwards. If a crash forces a change, it is listed as a deviation.
- #523 changes 813 files mechanically. It is reported on its own and is in no held-out number.

## Success

1. **False alarms.** Of the held-out pull requests, at most 5% are failed by form B for a violation they did not add.
   Every reported addition is read, or a seeded random 60 if there are more.
2. **Worth it.** Over the held-out pull requests form B reports at least 20 added violations, from at least 3 rules that have
   no checker today, and a blind reader finds at least 70% of them (all, or a seeded random 40) worth fixing in that
   pull request. The reader is a fresh agent that gets the rule's text and the code. A second one reads ten of them again;
   their agreement is reported.
3. **It does not get in the way.** For pairs of pull requests that were open at the same time, count how often form A's
   file would conflict or be wrong after both merged, although neither broke the rule. Form B must have none.
4. **Speed.** Under 30 seconds for one pull request.

## How each number is read

- (1) A pull request counts as falsely failed when *any* read addition of it is false. An addition is false when the base
  already holds the same violation (moved, renamed, reformatted code), or when the code does not break the rule as the
  checker states it. Both kinds are listed apart. The denominator is every held-out pull request but #523.
- (2) The strict reading is taken: the 20 are counted only over rules without a checker today. Ruff rules and AGENTS.md
  rules are also reported apart. The random seed of every draw is 560.
- (3) Two pull requests are a pair when the later merged one was opened before the earlier one merged. Form A's file is
  simulated as text with one line per rule and package, each pull request writing the lines whose count it lowered, and
  joined with git's own `git merge-file`. *Conflict*: git reports one. *Wrong*: git merges cleanly and a count differs from the true
  one. The headline takes only pairs in which neither pull request added a violation. For form B the counterpart is
  measured: whether its verdict on a pull request's own branch (merge base to branch tip) differs from its verdict on the merge.
- (4) The wall time of the command on the four-core machine, the slowest held-out pull request deciding.

## What refutes it

Any of the four numbers missed refutes that point for that form, and the report says so. The idea as a whole is refuted when
form B misses (1) or (2): a gate that accuses wrongly, or that names what nobody would fix, is worse than reading.

## Deviations

Settled while building, on the tuning set only, before the freeze at commit 71e0eb3d1:

- **13 of the 15 checkers run, not all.** The package boundary checker is left out: `code-rules new-crossings` already
  compares it with the base, and it needs the installed workspace. The hand-built address checker is left out: it reads only
  the installed package, not the files of another commit.
- **The docstring checker runs without importing the checked file**, because a commit's files cannot be imported safely.
  It therefore reports no method, only modules, classes, fields and functions.
- **Ruff rules on**: C901 with a limit of 10 (the complexity rule of the protocol), PLR2004, FBT001, FBT003, TRY003
  (outside tests), PTH. Too many arguments (PLR0913) and unused arguments (ARG001, ARG002) were tried and dropped: they are
  not rules of AGENTS.md, and most hits were interface methods or fixtures.
- **Edges of the AGENTS.md rules**: a `try` with only a `finally` is allowed; a file needs `# %%` headers once it has two
  top-level definitions; an unfrozen dataclass is not reported when it has a base that could forbid freezing or when its file
  assigns one of its fields.
- **Known limit accepted**: a `try` moved into a differently written function of the same file counts as one removed and one added
  (seen in #142). Its total stays level, but form B names it as added.
- History ends at the merge of #560 (f5622eafe). Main moved on while the experiment ran; later merges are not read.

Noted while measuring, after the freeze. No rule, limit or matching step changed:

- Four docstrings were added to `debt/syntax_rules.py`, and the scripts in `measure/` were tidied. Behaviour is the same.
- A third blind reader read 26 of the 38 additions from rules that already have a checker. This was not planned and
  counts towards no success number.
- Every pull request is judged by today's rules. The rule on turning paths into text reached main (#485) after #508, #513
  and #533 merged; their four additions of it are counted, and are not called false.
- (3) was also run over every pull request up to #560, as context only.
