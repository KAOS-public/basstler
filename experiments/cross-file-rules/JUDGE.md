# Rules that see the whole repository: what an independent judge found

The judge did not build the experiment. It read the code at `8c6a33596` and measured with its own
scripts on 23 December 2026.

**Verdict: the measurements can be repeated. "Land the positional rule and its fixer now" is not
right yet.** If it lands, then as a hint, with a fix the author asks for.

| Claim | Judge |
| --- | --- |
| Protocol, then freeze, then samples | Holds, by the dates of the commits. |
| Positional call: 60% worth changing, reached on both projects | Holds by the letter only. Of 15 places the judge drew, 6 were worth changing (40%). The noise is pairs everybody knows the order of, such as first and last line, or base and head. Four places in litestar are no evidence. |
| The fixer names arguments safely | Safe on basstler: 20 of 20 names read are right, the tests of two packages pass. **Wrong in general:** five kinds of call broke, see below. |
| 0 places left alone | By construction. Calls whose function is not found never become a hit: 1,259 of 2,634 calls outside tests. |
| Other rules: hint, hint, drop | Holds. The readers' counts and the 59 comments with 9 reported add up. |
| The map of 140 rules | Holds. 12 of 13 read are in the right group. |

## Calls the fixer breaks

An override written as a lambda; a method replaced on one object; parameters named with two leading
underscores; a class replaced by its decorator; and `super()` where two parents share a base. In the
last one the two values were **swapped without an error** when the sibling class orders its
parameters differently.

## What the report leaves out

- **Size.** The rule needs the catalogue in `packages/code-catalogue`, which is not on main. The rule
  and its fixer load 1,921 new lines and 5,349 of the catalogue, before tests.
- 48 of the 184 places are in files that are not on main, so 136 remain there.
- `AGENTS.md` holds no such rule: it is a new one and needs the maintainer's yes. As a check it would
  fail a commit, too strict for something useful about half the time.

## Before landing

Land the catalogue only if it is wanted for its own sake; refuse the five calls above; leave out pairs
with a known order; then measure again on a project with at least 30 places. 94 of the 184 places call
a plain function, so a small version that follows imports might reach half of them without the
catalogue. Nobody has built it.
