# Protocol: rules that see the whole repository

Written and pushed before anything was built. The numbers under *Success* never change afterwards; what
was done differently is listed at the end, under *Deviations*.

## Problem

`AGENTS.md` states over a hundred rules and only about 17 have a checker. People keep the rest by reading.
The experiment `experiment/explicit-code-rules` built six rules that read one file at a time. Most of their
hits were noise, because one file cannot tell what a base class, a caller or another module does.

## Hypothesis

Rules that see the whole repository, through the catalogue of definitions in `packages/code-catalogue`, find
places that are mostly worth changing, and can change part of them by themselves without breaking anything.

## What is built

1. A map of every rule of `AGENTS.md`: checked by a script today, checkable with one file, checkable with
   the whole repository, or needs a person.
2. Four rules, each written as ordinary Python over the catalogue and as a query in EQL (krrood's query
   language), where EQL can express it:

| Rule | One hit is | Fixer |
|---|---|---|
| a. repeated field | one field name and type that two or more classes declare themselves, none inheriting it from another or from a common base | a `Has<Field>` mixin |
| b. positional call | one call to a function of the repository with two or more positional arguments | keywords from the function's signature |
| c. repeated body | one group of functions whose bodies are the same code | none |
| d. unused outside tests | one function, method or class that only tests use | none |

Two enums or two sets of literals with the same values are left out of rule c: another experiment builds them.

A fixer refuses whatever the source does not decide, and lists it with its reason.

## Repositories

- basstler, at the commit this branch starts from: `df7cb823e`.
- litestar (https://github.com/litestar-org/litestar), a public web framework, at tag `v2.25.0`. No rule was
  tuned on it, here or in the earlier experiment. It was named here before its code was opened.

## Measure

1. *Tuning.* On basstler only. The hits read for tuning are drawn with seed 1 and never counted.
2. *Freezing.* The rules are committed, and that commit is named in the report, before the counted samples are
   drawn and before any rule runs on litestar. After this, no rule changes.
3. *Counted samples.* For each rule and repository, `random.Random(20261223).sample` of its hits in the order
   of path and line, 30 of them, or all when there are fewer; on basstler without the hits read for tuning.
4. *Reading.* A fresh agent reads each sample. It gets the rule's text and the code of each hit, and not this
   protocol, the author's opinion or the other rules' results. It answers for each hit: *worth changing*,
   *correct but not worth changing*, or *false alarm*. A second fresh agent reads the first ten of the 30, and
   the report gives how often the two agree.
5. *Fixers.* Each fixer runs over the whole of basstler. `ruff check`, `ruff format --check`, the rules check
   and every test suite run before and after.
6. *Review comments.* Every review comment on basstler's pull requests is read, and those asking by hand for
   what a rule finds are listed by pull request and commit. At the commit the comment was made on, does the
   rule report that place? At the last commit of the same pull request, is it silent there? Only counts, commits and pull
   request numbers are published.

## Success

1. At least two rules where the blind reader finds at least 60% of the 30 hits worth changing, on basstler and
   on litestar each.
2. Each fixer, applied to the whole of basstler, leaves ruff, the rules check and every test suite as they
   were before, or refuses; what it refused is listed.
3. For at least one rule, at least 5 places where a reviewer had asked by hand for exactly this.

Each is reported as met or refuted, per rule.

## What refutes it

- Fewer than two rules reach 60% on both repositories: seeing the whole repository does not make rules precise
  enough.
- A fixer changes the result of ruff, the rules check or a suite: it is not safe to run unattended.
- No rule fires at 5 places a reviewer asked about: the rules find something, but not what reviewers spend
  their time on.

A sample with fewer than 30 hits is judged by the same 60%, and the report says how many hits it holds.

## Deviations

- While building, the author saw every hit on basstler of `repeated-body` (30) and `unused-method` (34) and most
  of `repeated-field` (80), because there are so few. They cannot be left out of the basstler samples as planned,
  so for these three the basstler numbers are on hits the author had seen; litestar's are not. For
  `positional-call` the 40 hits seen (seed 1) are left out of its sample.
- The throwaway commits the test suites make are not signed while the suites are timed and compared: signing
  them goes through a slow program of this machine. Before and after are run the same way.
- Which `positional-call` hits had been seen was read from the record of the work, not only from the seed-1
  draw: 51 of 184 are left out (`hits/seen-while-tuning.txt`), not 40.
- Two rules were narrowed while tuning, before they were frozen: `repeated-field` needs the same documentation
  too, or an existing `Has...` mixin; `positional-call` reports only calls whose positions could mislead, not
  every one with two positional arguments. `unused-method` covers functions and methods, not classes.
- The readers were started from the command line as separate processes without tools, project files or
  memory. Each got one rule's text, one line saying what the project is, and the code of the hits.
- The field fixer crashed on litestar, on a class standing within an `if`. It was corrected after the freeze, with
  a test; its changes to basstler are the same bytes as before. No rule changed.
- The suite of `packages/basstler` was first run with `BASSTLER_PYTHON` still naming this machine's shared
  installation, so its shell scripts ran other code; 81 tests failed for that reason. All its runs were repeated with
  the variable naming the checkout under test. Only the repeated runs count.
- 70 browser tests of `packages/hub` look for a browser version this machine lacks. They were run once more with a
  folder that offers the installed version under that name.
