# Rules that see the whole repository

An independent judge disagrees with landing the first part now: see [JUDGE.md](JUDGE.md).

**In short.** Go on with a part of it. Finding calls whose arguments can be swapped unnoticed, and naming those
arguments, works well enough to land, with a range
that still allows 42%. The other three rules are useful as hints in basstler only. The main
question, "are such rules precise enough in any project?", is answered **no**: one rule of four, not two.

## The problem

`AGENTS.md` holds 140 rules. A script keeps 25 of them (18%); people keep the rest by reading. Rules that read one
file at a time were tried before and were mostly noise, because one file cannot show who calls a function or
what a base class already has.

By the author's own sorting ([every rule, with the reason](RULES_MAP.md)):

| What could keep the rule | Rules | Share |
|---|---|---|
| a script, today | 25 | 18% |
| a script reading one file | 44 | 31% |
| a script reading the whole repository | 33 | 24% |
| only a person | 38 | 27% |

## The idea

basstler already has a *catalogue*: a list of every class, function and call of a commit. Four rules read it:

- **repeated field**: several classes declare the same field, with the same type and the same description, and share
  no base. A *fixer* (a program that makes the change itself) moves it into a small shared class, `Has<Field>`.
- **positional call**: a call hands over values without names where a swap would go unnoticed (two of the same
  type), or where a bare `None` or `True` says nothing. A fixer writes the names.
- **repeated body**: two functions hold the same code.
- **unused method**: only tests, or nothing at all, use it.

## Try it

```bash
basstler cross-file-rules survey --leave-out test_support/basstler_testing/dataset
```

It changes nothing. `basstler cross-file-rules fix positional-call` changes the files and lists what it left
alone; run `ruff check --fix --select F401` and `ruff format` on them afterwards, as was done for every number here.

## What was measured

Rules were frozen at commit `2aa65fe68`, before the samples were drawn and before litestar (a public web framework,
`v2.25.0`) was opened. Readers were fresh language-model processes that saw only the rule and the code.

**1. At least 60% of hits worth changing, on both projects, for two rules: refuted.** One rule reaches it.

| Rule | basstler: hits | worth changing (95% range) | litestar: hits | worth changing (95% range) | Reached on both |
|---|---|---|---|---|---|
| positional call | 184 | 18 of 30, 60% (42-75%) | 4 | 3 of 4, 75% (30-95%) | yes, barely |
| unused method | 34 | 18 of 30, 60% (42-75%) | 10 | 2 of 10, 20% (6-51%) | no |
| repeated body | 30 | 15 of 30, 50% (33-67%) | 141 | 5 of 30, 17% (7-34%) | no |
| repeated field | 80 | 11 of 30, 37% (22-54%) | 30 | 0 of 30, 0% (0-11%) | no |

Hits that were plainly wrong are rare: 7 of 120 on basstler, 2 of 74 on litestar. The others are right but not worth
the change. A second reader gave the same answer on 34 of 40 hits on basstler and 23 of 34 on litestar. They differed
most on litestar's repeated fields: 0 of 10 worth changing for one, 5 of 10 for the other.

**2. Each fixer leaves ruff, the rules check and the tests as they were: met by both.**

| Fixer, on all of basstler | Changed | Left alone, with the reason listed | ruff, rules check |
|---|---|---|---|
| names for arguments | 184 places in 83 files | 0 | pass |
| shared field | 53 places in 25 files | 168 | pass |

All 18 test suites ended test for test as before: 5,735 tests pass, and the same 10 fail without any change of ours
([before](suites/before.txt), [shared field](suites/after-mixin.txt), [names](suites/after-keyword.txt)). One part is
less direct: the 70 tests that need a browser ran after the shared-field fixer only together with the other one.

The 168 left alone: 83 have no module both classes may import, 34 are described differently, 15 are built by
position, 11 have a default value, 9 would be alone after the others were refused, 16 for four rarer reasons
([every one](fixes/basstler.repeated-field.jsonl)). A stronger form that names the arguments of *every* call
changes 4,862 and refuses 3,207; it passes ruff and the rules check but was not run against the tests.

**3. At least 5 places where a reviewer asked for exactly this: met by one rule.** Of basstler's 3,017 review
comments, 59 ask to share a repeated field. The rule reports 9 of those places at the commit the comment was made on,
and is silent on 8 of the 9 by the end of the pull request (185, 275, 288 twice, 412, 419, 426, 439). It misses 50,
29 of them because the two fields are described in different words. Repeated body: 3 asked, 0 found. The other two:
nobody asked.

**Python or query language?** Each rule was also written as a query in EQL, krrood's query language, and finds the
same hits. Python is shorter (6 to 16 lines against 9 to 41) and, on basstler, 145 to 1,150 times faster: the four
take 0.01 seconds together, the queries 3.9. The machine was busy (load 11 to 14), so only the size of
the gap counts. Keep Python.

## What it does not do

- litestar gave only 4 and 10 hits for two rules, so their ranges are wide.
- The author had seen the basstler hits of three rules while building them; only positional call was sampled unseen.
- The readers are models, not basstler's maintainers. The author chose which comments ask for a repeated field, and
  counted a field as settled when it was gone or renamed too.
- "Unused" means the name is written nowhere else. A public library's users are not seen, which is why it does badly
  on litestar.
- The shared-field fixer makes correct but plain text ("Something that holds its upstream"), and can make the same
  small class in two packages: `HasTree` and `HasItemIdentifier` each appear twice. A person must read its result.
- The shared-field fixer crashed on litestar at first, on a class inside an `if`; it was mended after the freeze. No
  fixer's result was tested on litestar.
- Everything ran on one machine with Linux.

## Recommendation: split it, land the first part, go on with the second

1. Positional call: the rule and its fixer, as a rule of `basstler code-rules`.
2. The 184 changes that fixer makes to basstler, as a change of its own.
3. Unused method: a list to look at now and then, never a check that blocks. The reader found 18 to delete.
4. Repeated field: shown to the author of a change as a hint, for classes in one module or package. Next question:
   does it catch more of the 50 missed requests when descriptions may differ, and how much noise does that add?
5. Drop repeated body as a rule of its own, and drop the EQL versions.

## Check the numbers

[PROTOCOL.md](PROTOCOL.md) has the plan and what was done differently; `tally.py` recounts the readers and the
comments, `sample_hits.py` redraws the samples, `list_fixes.py` the fixes, `compare_query.py` the timings and
`compare_suites.py` the test runs.
