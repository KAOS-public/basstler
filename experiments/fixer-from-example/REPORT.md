# Can one correction become a fixer?

**Two of the three goals fixed beforehand are met, one is refuted.** One corrected line is
often enough to find and correct the same mistake everywhere. But a learned rule can break
tests without noticing, so a person has to read its changes and the tests have to run.

## The problem

basstler finds many mistakes, but corrects only six kinds by itself. The program that
corrects one kind is called a *fixer* here. Each of the six was written by hand, in 133 to
450 lines. Every other correction is made by hand, again and again.

## The idea

Show one correction: a file before and the same file after. A *rule* is learned from it:
what to look for, which parts may be anything, and what to write instead. Two ways were
tried:

- **A, a program** compares the two versions and keeps what several examples share.
- **B, a language model** sees only the examples and writes the rule. It is told what fails
  on those examples, and never sees the hand-written fixers.

## Try it

```
basstler code-rules learn before.py after.py > rule.py
```

This prints the rule (about 2 seconds, at a load of 9 on 4 cores). To see every place it
would change on one page, before and after, the rare ones first:

```
basstler code-rules places rule.py --page places.html
```

With `dataset/rule-fixes/LocaleEncodingChecker/nested-calls`, one changed line, A learns:

```
SOURCE.read_text(**OTHERS)            ->  SOURCE.read_text(encoding="utf-8", **OTHERS)
VALUE.write_text(VALUE_2, **OTHERS)   ->  VALUE.write_text(VALUE_2, encoding="utf-8", **OTHERS)
```

In two older versions of basstler this rule changes 383 places, each exactly as the
hand-written fixer does. The hand-written one changes 73 more, of kinds this example never
showed.

## Goal 1: match at least 4 of the 6 hand-written fixers. Met, 5 of 6

To match, at least 95% of the rule's changes must be the hand-written fixer's (*right*), and
it must make at least 80% of that fixer's changes (*found*). Rules come from three examples,
or two for text files, which has only two. For B the middle of three runs counts. In
brackets is the range the true share lies in with 95% certainty.

| Fixer | A right | A found | B right | B found | Match |
|---|---|---|---|---|---|
| Bash started by name | 14/17 (59 to 94%) | 14/15 | 15/15 (80 to 100%) | 15/15 | B |
| Removing a folder | 19/19 (83 to 100%) | 19/19 | 19/19 (83 to 100%) | 19/19 | A and B |
| File addresses | 3/3 (44 to 100%) | 3/3 | 1/1 (21 to 100%) | 1/3 | A |
| Text encoding | 438/462 (92 to 96%) | 438/456 | 440/440 (99 to 100%) | 440/456 | B |
| Text files | 481/481 (99 to 100%) | 481/765 | 680/680 (99 to 100%) | 680/765 | B |
| Paths as text | 47/882 (4 to 7%) | 47/72 | 16/17 (73 to 99%) | 16/72 | none |

- File addresses has only three places, and one of them is wrong in both fixers (see goal
  2). Without it, 4 of 6 match, which is still enough.
- B is not steady: its three runs found 440, 440 and 353 of 456 text encodings.
- More examples do not always help A. For text encoding, one or two examples gave only right
  changes; a third added 24 wrong ones.

## Goal 2: never break a file or a test without saying so. Refuted

None of the 24 rules applied left a file that does not parse. But two of A's rules broke tests, and
their own check said nothing:

- **File addresses**: the rule turns `f"file://{path.as_posix()}"` into
  `path.as_posix().as_uri()`. A text has no `as_uri`, so three tests fail. The hand-written
  fixer makes exactly the same change, and the line is still on main today
  (`packages/hub/tests/plan_site/test_plans_checkout.py`).
- **Text encoding**, learned from three examples: the rule adds `encoding` to *every* call of
  a method named `open`, also where that is no file. 53 tests fail.

Each rule was applied to the whole repository at `de82ea252`. Then the tests of the `rules`
package and every test file the rule changed were run. *Samples* are files that hold a
mistake on purpose, so that a checker can be tested on them. Correcting one breaks its test,
whoever corrects it, so these are counted apart.

| Rule | A: tests broken, of samples | B: tests broken, of samples | Hand-written, the same way |
|---|---|---|---|
| Bash started by name | 0, 2 | 0, 2 | 0, 2 |
| Removing a folder | 0, 4 | 0, 4 | 0, 4 |
| File addresses | **3**, 0 | changes nothing here | **3**, 0 |
| Text encoding | **53**, 2 | 0, 2 | 0, 2 |
| Text files | 0, 2 (105 files changed) | 0, 3 (103 files changed) | not yet run |
| Paths as text | not run | 0, 0 | 0, 0 |

A's rule for paths stopped with an error on one file and reported that itself, so its tests
were not run. Not run for the others: the test files a rule did not change, outside `rules`.
16 browser tests cannot run here, with or without a rule.

## Goal 3: three new rules from past commits that a reader accepts. Met, 5 rules

The commits of pull requests #498 to #520 were searched for the same small rewrite made
three times or more. That gave 21 groups. The first two edits of each taught a rule, which
would have made 62 of the 77 later edits. But 75 of those are in the same commit, and
none is in #521 to #560, so this does not show that a rule saves work in a *later* pull
request. A also formed the groups, which is kind to it.

Three language model runs that knew nothing of the origin judged ten changes of each rule.
Wrong changes mixed in were never accepted (0 of 36). These five rules got 10 of 10 each,
and I propose them:

| Rule | Places on main today |
|---|---|
| `"--quiet"` becomes `GitOption.QUIET` | 216 |
| `"--force"` becomes `GitOption.FORCE` | 9 |
| `"--detach"` becomes `GitOption.DETACH` | 8 |
| `"--name-only"` becomes `GitOption.NAME_ONLY` | 7 |
| `"--heads"` becomes `GitOption.HEADS` | 7 |

They are really one rule: *a git option written as text becomes its named constant*. And 245
of the 247 places are in test code. One of the other two must be refused: in
`packages/core/src/basstler/affected_tests.py` the core package would import from the git
package, which it may not. The readers accepted that one. Two rules with enough places were
turned down: `"-m"` (2 of 10) and `dataclass` to `dataclass(frozen=True)` (0 of 10).

## What it does not do

- It does not know what type a value has. That is why paths as text fails, and why goal 2 does.
- It changes expressions only, not whole statements and not several files together.
- It corrects test samples that hold a mistake on purpose. So do the hand-written fixers.
- It does not check that one package may import from another.
- A rule for a very general name can write broken code, as the one for `dataclass` does.
- No person has judged the changes; the readers are language models.

## Recommendation: split and land

Land A as a tool that *proposes* changes. Add B only after that. Small pull requests, in
this order:

1. Correct the hand-written file address fixer (goal 2). It is wrong on main today, whatever
   becomes of the rest.
2. The form of a rule, and finding and changing its places.
3. `code-rules learn`, which learns a rule from before and after.
4. `code-rules places`, the page to read before anything is changed, with the check that
   every changed file parses and every name is defined. Add the check of imports between
   packages here.
5. One rule for git options written as text, for every member of `GitOption`, not five.
6. Later: B as a second source of rules, run on the same examples and checks.

## Recompute it

Everything is in this folder: `PROTOCOL.md` (goals, and what was done differently),
`learned/` (every rule), `results/` and `harness/`.

```
tar xzf results/places.tgz -C /tmp/recheck
cd harness && ../../../.venv/bin/python compare.py /tmp/recheck/places
```

prints the table of goal 1 for every number of examples. `results/groups.json` holds the
groups of goal 3 and every later edit, `results/readers/` each answer of the readers, and
`results/suites.json` the tests of goal 2. Way A in goal 1 is the version of commit
`e984c84a4`; the later version, used in goal 3, corrects five faults found on the way.
