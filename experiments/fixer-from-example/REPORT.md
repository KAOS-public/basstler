# Can one correction become a fixer?

An independent judge says not to land the learner yet: see [JUDGE.md](JUDGE.md).

**Yes, as a proposal that a person reads.** Two of the three goals fixed beforehand are met,
one is refuted: a learned rule can break tests without noticing.

## Problem

basstler corrects six kinds of mistake by itself. The program that corrects one kind is
called a *fixer* here. Each was written by hand, in 133 to 450 lines. Every other correction
is made by hand again and again.

## Idea

Show a file before and after one correction, and learn a *rule* from it: what to look for,
what may vary, what to write instead. **A** is a program that compares the two versions.
**B** is a language model that sees only the examples, never the hand-written fixers.

## Try it

```
basstler code-rules learn before.py after.py > rule.py
```

`basstler code-rules places rule.py --page places.html` then shows every place it would
change. From one corrected line (`rule-fixes/LocaleEncodingChecker/nested-calls`) A learns to
add `encoding="utf-8"` to `read_text` and `write_text`. In two older versions of basstler
that changes 383 places, all exactly as the hand-written fixer does; that one changes 73 more.

## Result

**Goal 1, match at least 4 of 6 hand-written fixers from at most three examples: met, 5 of 6.**
A match has at least 95% of its changes *right* (the same as the hand-written fixer's) and
*finds* at least 80% of that fixer's. In brackets: where the true share lies with 95%
certainty. For B the middle of three runs counts.

| Fixer | A right | A found | B right | B found | Match |
|---|---|---|---|---|---|
| Bash started by name | 14/17 (59 to 94%) | 14/15 | 15/15 (80 to 100%) | 15/15 | B |
| Removing a folder | 19/19 (83 to 100%) | 19/19 | 19/19 (83 to 100%) | 19/19 | A, B |
| File addresses | 3/3 (44 to 100%) | 3/3 | 1/1 (21 to 100%) | 1/3 | A |
| Text encoding | 438/462 (92 to 96%) | 438/456 | 440/440 (99 to 100%) | 440/456 | B |
| Text files | 481/481 (99 to 100%) | 481/765 | 680/680 (99 to 100%) | 680/765 | B |
| Paths as text | 47/882 (4 to 7%) | 47/72 | 16/17 (73 to 99%) | 16/72 | none |

File addresses has only three places, one of them wrong in both fixers. Without it, 4 of 6
still match. B is not steady: its runs found 440, 440 and 353 text encodings.

**Goal 2, never break a file or a test without saying so: refuted.** Every changed file
parses, but two of A's rules broke tests and their own check said nothing:

- File addresses, 3 tests: it writes `path.as_posix().as_uri()`, and a text has no `as_uri`.
  **The hand-written fixer makes the same mistake, and still would on main today**, in
  `packages/hub/tests/plan_site/test_plans_checkout.py`.
- Text encoding from three examples, 53 tests: it adds `encoding` to every call named `open`.

B's middle runs broke no such test. All rules but those for paths and file addresses also
break 2 to 4 tests of samples that hold a mistake on purpose; the hand-written fixers do too.

**Goal 3, three new rules from past commits that a reader accepts: met, 5 rules.** Three
language model runs, not told the origin, accepted 10 of 10 changes of each, and none of 36
wrong changes mixed in. I propose:

| Text | becomes | Places on main today |
|---|---|---|
| `"--quiet"` | `GitOption.QUIET` | 216 |
| `"--force"` | `GitOption.FORCE` | 9 |
| `"--detach"` | `GitOption.DETACH` | 8 |
| `"--name-only"` | `GitOption.NAME_ONLY` | 7 |
| `"--heads"` | `GitOption.HEADS` | 7 |

This is really one rule, and 245 of its 247 places are in test code. One place must be
refused: `packages/core/src/basstler/affected_tests.py` may not import from the git package.
The rules would have made 62 of 77 later edits, but 75 of those are in the commit they were
learned from: nothing shows yet that a rule helps a *later* pull request.

## What it does not do

- It does not know a value's type, which is why paths as text fails.
- It changes expressions only, not statements or several files together.
- It does not see that one package may not import from another.
- A rule for a general name can write broken code (`dataclass`: 0 of 10 accepted).

## Recommendation: split and land

A first, as a tool that proposes; never without a person reading and the tests running.

1. Correct the hand-written file address fixer. It is wrong whatever becomes of the rest.
2. The form of a rule, and finding and changing its places.
3. `code-rules learn`.
4. `code-rules places`, with its checks, adding the one for imports between packages.
5. One rule for every git option written as text.
6. Later, B as a second source of rules.

## Not measured

- Tests were run at `de82ea252`: all of the `rules` package and every test file a rule
  changed. Other test files were not run, nor were two of B's three runs where their changes
  differ (text files), nor A's rule for paths, which stopped with an error and said so.
- For the hand-written text file fixer the `basstler` package's tests were stopped unfinished.
- 16 of the browser tests cannot run here, with or without a rule.
- No person has judged the changes.

## Recompute

`tar xzf results/places.tgz -C <folder>`, then in `harness/`, with the Python of this
checkout, `python compare.py <folder>/places` for goal 1 and `python count_answers.py` for
goal 3. Goal 2 is in
`results/suites.json`. A in goal 1 is commit `e984c84a4`; goal 3 uses a later version with
five faults corrected (`PROTOCOL.md`, *Deviations*).
