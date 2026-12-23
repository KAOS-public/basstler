# Debt may only fall: report

An independent judge checked this report: see [JUDGE.md](JUDGE.md).

**Recommendation: drop it as a gate.** The comparison itself works, but the rules it would switch on mostly name things
nobody would fix, and it misses three of the four success numbers. One bug found on the way deserves a small pull request.

## Problem

AGENTS.md has over a hundred rules; about 17 have a checker, a script that finds code breaking the rule. Old code breaks
many of the others, so switching on a checker means cleaning the whole repository first.

## Idea

Call every place that breaks a rule *debt*. A gate looks only at what a pull request does to the debt: it may stay or fall,
never rise. Three forms were compared:

- **A**: a file in the repository holds the allowed count per rule and package.
- **B**: no file. The code before and after is compared directly, so code that was moved, renamed or reformatted is not new debt.
- **C**: B, and it also lists old debt left in any function or class the pull request changed, as advice or as a failure.

## Try it

    .venv/bin/basstler code-rules debt 535de74a4^1 535de74a4

It takes about 11 seconds and shows what #514 added. `debt-history.html` shows the debt of each rule over all of main.

## Result

The tool was built on pull requests below #498, frozen, then run on the 51 merged ones from #498 to #560 (without #523).

| Success number | A: file | B: no file | C: advice | C: gate |
|---|---|---|---|---|
| 1. At most 5% failed wrongly | **refuted**, 3 of 51 (5.9%) | **refuted**, 3 of 51 (5.9%) | as B | **refuted**, 22 of 51 fail for old debt (43%) |
| 2. At least 20 additions from rules without a checker, 70% worth fixing | **refuted**, same pull requests | **refuted**, 14 found, 3 worth fixing (21%) | as B | as B |
| 3. No conflict when neither broke a rule | **met**, 0 of 42 pairs | **met**, 0 | as B | not measured |
| 4. Under 30 seconds | **refuted**, 135 s | **refuted**, slowest 37.6 s, 49 of 51 under | as B | as B |

**1, wrong failures.** B failed 16 pull requests with 52 additions. All 52 were read. None was old code that had only moved. Three
were wrong because the code is allowed: a `try` that #505 itself wrote into AGENTS.md as the one exception, an `open()` on a
number instead of a path (#513), and a base class that cannot be frozen because its subclass changes (#544). The
limit allows two such pull requests; there were three. The blind reader was stricter: 7 of the 14 additions below do not break the rule as
written, which would make it 6 of 51.

**2, worth fixing.** The 14 are 7 files without `# %%` headers, 5 from ruff rules, 1 `try` and 1 unfrozen dataclass. The 3 worth fixing are
all missing headers, in test files of more than 100 lines. A second reader read ten again and agreed on all ten.

**3, conflicts.** In none of the 42 pairs open together did both pull requests change a count, so this says little: A's weakness was not
seen, nor ruled out. Counting pairs where one did add debt, A's file conflicts in 7 of 104. B gave the same answer on the
pull request's own branch as on the merge for all 51, although main had moved in 19.

**4, speed.** Half take under 12 seconds. The time goes into the existing checkers, not the matching.

**C** left 50 old places in 22 pull requests. As a gate it would fail 31 of 51 instead of 16.

**#523, on its own** (813 files): 1827 removed, 49 added, all 49 wrong. The existing encoding checker takes any method named `open` for
opening a file as soon as it is given keyword arguments, such as `listed.open(head=..., base=...)`.

**Rules that already have a checker** gave the other 38 additions, because those checkers run only in the local commit hook,
never in CI. A third reader read 26: all break the rule, 9 are worth fixing (35%). This was not planned and counts for nothing above.

## What it does not do

- 13 of the 15 existing checkers run; the docstring checker does not look at methods.
- A `try` moved into a differently written function counts as one removed and one added.
- Old pull requests are judged by today's rules. Four additions break a rule that did not exist yet.
- The readers are AI agents, and "wrong" in number 1 is my own reading. All cases and answers are in `readers/`.

## If something is kept

1. **Worth a pull request now:** fix the encoding checker so a method named `open` with keyword arguments is not reported. It is
   independent of the gate and clears 49 of today's 63 reports.
2. **Only as a new experiment:** the `# %%` rule for files over about 100 lines. All 3 long files were worth fixing and all 4 short
   ones were not, but that limit was seen in the results, so it needs fresh pull requests to prove it.

## Recompute

From the repository root with `.venv/bin/python experiments/debt-only-falls/measure/`: `replay.py <file> held-out` (all comparisons),
`additions.py` (the 52 with their code), `reader_cases.py` (the draws), `pairs.py 498 560`, `branch_verdicts.py`, `check_total.py`
(the history's sum equals a full count: 579 and 579), and `bash speed.sh` with `data/held-out-merges.txt`. How each number is read, and every deviation: `PROTOCOL.md`.
