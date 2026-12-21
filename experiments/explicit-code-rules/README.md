# Six explicit-code rules, measured

An experiment on six rules a checker decides from one file's source. Nothing here is meant to merge: a rule
that is accepted becomes a small pull request of its own.

## Run it on any Python repository

```sh
git clone --branch experiment/explicit-code-rules https://github.com/KAOS-public/basstler
uv run --project basstler --package basstler basstler code-rules survey /path/to/repository --findings findings.jsonl
```

It reads the Python files git tracks and never runs or changes them. `--rule <name>`, repeatable, chooses rules.
`findings.jsonl` holds every hit, one JSON object a line. Run it from a directory other than the surveyed
repository: a `basstler_playbook.py` in the working directory is loaded.

## What was read

| Repository | Commit | Files | Lines | Functions |
|---|---|---|---|---|
| basstler | `7200a4fd` | 1014 | 177,963 | 8,391 |
| cognitive_robot_abstract_machine | `d2043a04` | 3175, and 1 that is deliberately not valid Python | 761,343 | 34,894 |

## Results

Each hit was read in its context and labelled *useful* (worth changing), *not worth it* (the finding is correct,
the change is not worth making) or *false alarm* (the rule is wrong there). The labels are one reader's judgement.
Round 1 measured the rules as first built (`a4f3cfe2`), round 2 the narrowed rules (`f1c96137`) on a sample without any hit of round 1.

| Rule | Repository | Round | Hits | Per 1000 functions | Read | Useful | Not worth it | False alarm |
|---|---|---|---|---|---|---|---|---|
| untyped-annotation | basstler | 1 | 241 | 28.72 | 30 | 5 | 12 | 13 |
| | | 2 | 192 | 22.88 | 30 | 4 | 14 | 12 |
| | cognitive_robot_abstract_machine | 1 | 1083 | 31.04 | 30 | 4 | 2 | 24 |
| | | 2 | 1000 | 28.66 | 30 | 7 | 5 | 18 |
| mechanism-word-name | basstler | 1 | 14 | 1.67 | 14 | 1 | 1 | 12 |
| | | 2 | 4 | 0.48 | none fresh | | | |
| | cognitive_robot_abstract_machine | 1 | 192 | 5.50 | 30 | 6 | 14 | 10 |
| | | 2 | 66 | 1.89 | 30 | 10 | 19 | 1 |
| method-ignores-self | basstler | 1 | 15 | 1.79 | 15 | 5 | 9 | 1 |
| | | 2 | 12 | 1.43 | none fresh | | | |
| | cognitive_robot_abstract_machine | 1 | 168 | 4.81 | 30 | 6 | 14 | 10 |
| | | 2 | 125 | 3.58 | 30 | 5 | 23 | 2 |
| attribute-chain | basstler | 1 | 327 | 38.97 | 30 | 5 | 15 | 10 |
| | | 2 | 210 | 25.03 | 30 | 5 | 23 | 2 |
| | cognitive_robot_abstract_machine | 1 | 2371 | 67.95 | 30 | 2 | 13 | 15 |
| | | 2 | 1699 | 48.69 | 30 | 3 | 17 | 10 |
| parameter-shadowed-by-module-value | basstler | 1 | 4 | 0.48 | 4 | 0 | 1 | 3 |
| | cognitive_robot_abstract_machine | 1 | 1 | 0.03 | 1 | 0 | 0 | 1 |
| restating-docstring | basstler | 1 | 262 | 31.22 | 30 | 3 | 27 | 0 |
| | cognitive_robot_abstract_machine | 1 | 1464 | 41.96 | 30 | 1 | 27 | 2 |

*None fresh*: every hit left was already read in round 1, so there is no independent second number. The 4
mechanism-word-name hits left are 1 useful, 1 not worth it and 2 false alarms; the 12 method-ignores-self hits
left are 5 useful and 7 not worth it. The last two rules were not narrowed, so they have one round.

## What the numbers say

- No rule is mostly useful. The best shares after narrowing are mechanism-word-name (10 of 30) and
  untyped-annotation (7 of 30), both on cognitive_robot_abstract_machine.
- **untyped-annotation** stays mostly noise: whether a value genuinely is anything does not show in one file. Its
  useful hits are raw mappings of a known file or payload, and types a docstring names but the annotation does not.
- **mechanism-word-name** after narrowing finds real cases, but many hits follow from a few class names, such as
  `WrappedField`.
- **method-ignores-self** after narrowing is nearly always correct and rarely worth acting on.
- **attribute-chain** is mostly noise: one read through a plain owner is the common case, and the shape of another
  library's objects does not show in one file.
- **parameter-shadowed-by-module-value** has too few hits to judge, and none of the 5 is useful. It also misses the
  function it was planned for, `paged_reader` at commit `55644bce`: its module values are imported from another file.
- **restating-docstring** is right about what it reports (58 of 60 do restate), but a docstring is mandatory on every
  field, so for most there is nothing better to say. Whether to change them is a matter of taste, and this is where the
  labels depend most on the reader.

## What was narrowed after round 1

- untyped-annotation: `*args` and `**kwargs`, and methods named `from_json` or `to_json`.
- mechanism-word-name: tests and fixtures, functions decorated with `functools.wraps`, and a parameter or field
  named after its type.
- method-ignores-self: cached properties, methods that only return a constant, and classes defined in a function.
- attribute-chain: tests and fixtures.

## What is not seen

A method of a class with a base in another file may override that base, and such a class may be a payload model. One
file cannot tell, so untyped-annotation, method-ignores-self and mechanism-word-name say nothing about its methods
and fields. That leaves out 1,599 of 3,782 methods in basstler (42%) and 11,732 of 19,889 in
cognitive_robot_abstract_machine (59%). A catalogue of definitions across files would decide them.

## The samples

`labelled-samples.jsonl` holds the 454 readings, one a line: rule, repository, round, seed, place in the draw, path,
line, finding, label and reason. The draw is Python's `random.Random(seed).shuffle` of one rule's lines of
`findings.jsonl` in file order, then the first 30 not already read; the seed is 511 in round 1 and 512 in round 2.
