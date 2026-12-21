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

`fixed-key-dictionary` is a variant of untyped-annotation, no rule, so `survey` leaves it out. It is
`basstler.code_rules.untyped_annotation.FixedKeyDictionaryChecker`, given to
`basstler.code_rules.survey.RepositorySurvey` in Python.

## What was read

| Repository | Commit | Files | Lines | Functions |
|---|---|---|---|---|
| basstler | `7200a4fd` | 1014 | 177,963 | 8,391 |
| cognitive_robot_abstract_machine | `d2043a04` | 3175, and 1 that is deliberately not valid Python | 761,343 | 34,894 |
| poetry (python-poetry/poetry) | `2ff8206a` | 452 | 82,871 | 3,464 |

## Results

Each hit was read in its context and labelled *useful* (worth changing), *not worth it* (the finding is correct,
the change is not worth making) or *false alarm* (the rule is wrong there). The labels are one reader's judgement.
Round 1 measured the rules as first built (`a4f3cfe2`), round 2 the narrowed rules (`f1c96137`) on a sample without any hit of round 1.
Round 3 measured the final untyped-annotation, its narrower variant, and the rules with few hits on a third repository,
poetry, which no rule was tuned on.

| Rule | Repository | Round | Hits | Per 1000 functions | Read | Useful | Not worth it | False alarm |
|---|---|---|---|---|---|---|---|---|
| untyped-annotation | basstler | 1 | 241 | 28.72 | 30 | 5 | 12 | 13 |
| | | 2 | 192 | 22.88 | 30 | 4 | 14 | 12 |
| | | 3 | 210 | 25.03 | 30 | 0 | 15 | 15 |
| | cognitive_robot_abstract_machine | 1 | 1083 | 31.04 | 30 | 4 | 2 | 24 |
| | | 2 | 1000 | 28.66 | 30 | 7 | 5 | 18 |
| | | 3 | 1023 | 29.32 | 30 | 5 | 6 | 19 |
| fixed-key-dictionary (variant) | basstler | 3 | 39 | 4.65 | 30 | 3 | 8 | 19 |
| | cognitive_robot_abstract_machine | 3 | 43 | 1.23 | 30 | 7 | 5 | 18 |
| | poetry | 3 | 8 | 2.31 | 8 | 2 | 5 | 1 |
| mechanism-word-name | basstler | 1 | 14 | 1.67 | 14 | 1 | 1 | 12 |
| | | 2 | 4 | 0.48 | none fresh | | | |
| | cognitive_robot_abstract_machine | 1 | 192 | 5.50 | 30 | 6 | 14 | 10 |
| | | 2 | 66 | 1.89 | 30 | 10 | 19 | 1 |
| | poetry | 3 | 24 | 6.93 | 24 | 5 | 9 | 10 |
| method-ignores-self | basstler | 1 | 15 | 1.79 | 15 | 5 | 9 | 1 |
| | | 2 | 12 | 1.43 | none fresh | | | |
| | cognitive_robot_abstract_machine | 1 | 168 | 4.81 | 30 | 6 | 14 | 10 |
| | | 2 | 125 | 3.58 | 30 | 5 | 23 | 2 |
| | poetry | 3 | 24 | 6.93 | 24 | 3 | 15 | 6 |
| attribute-chain | basstler | 1 | 327 | 38.97 | 30 | 5 | 15 | 10 |
| | | 2 | 210 | 25.03 | 30 | 5 | 23 | 2 |
| | cognitive_robot_abstract_machine | 1 | 2371 | 67.95 | 30 | 2 | 13 | 15 |
| | | 2 | 1699 | 48.69 | 30 | 3 | 17 | 10 |
| parameter-shadowed-by-module-value | basstler | 1 | 4 | 0.48 | 4 | 0 | 1 | 3 |
| | cognitive_robot_abstract_machine | 1 | 1 | 0.03 | 1 | 0 | 0 | 1 |
| | poetry | 3 | 0 | 0.00 | 0 | | | |
| restating-docstring | basstler | 1 | 262 | 31.22 | 30 | 3 | 27 | 0 |
| | cognitive_robot_abstract_machine | 1 | 1464 | 41.96 | 30 | 1 | 27 | 2 |

*None fresh*: every hit left was already read in round 1, so the basstler numbers of these two rules are tuned on the hits
they count; the independent numbers are those of the other two repositories. The 4
mechanism-word-name hits left are 1 useful, 1 not worth it and 2 false alarms; the 12 method-ignores-self hits
left are 5 useful and 7 not worth it. The last two rules were not narrowed.

## What the numbers say

- No rule is mostly useful. The best share after narrowing is mechanism-word-name's 10 of 30 on
  cognitive_robot_abstract_machine, and it falls to 5 of 24 on poetry, with 10 false alarms.
- **untyped-annotation** stays mostly noise: whether a value genuinely is anything does not show in one file. Its
  useful hits are raw mappings of a known file or payload, and types a docstring names but the annotation does not.
- **fixed-key-dictionary**, the variant that reports only raw dictionaries read by a literal or constant key, keeps 4 of
  the 9 useful hits read on basstler and none of the 16 read on cognitive_robot_abstract_machine, 5 of which were
  dictionaries. It is no cleaner: 38 of 68 are false alarms, mostly a `from_json` that already builds the class the
  finding asks for. Counted as hand-written parsers to replace with a validated model, those would be useful instead.
- **mechanism-word-name** after narrowing finds real cases, but many hits follow from a few class names, such as
  `WrappedField`.
- **method-ignores-self** after narrowing is mostly correct and rarely worth acting on. On poetry 6 of 24 are false
  alarms, mostly defaults another file overrides.
- **attribute-chain** is mostly noise: one read through a plain owner is the common case, and the shape of another
  library's objects does not show in one file.
- **parameter-shadowed-by-module-value** has too few hits to judge, and none of the 5 is useful. It also misses the
  function it was planned for, `paged_reader` at commit `55644bce`: its module values are imported from another file.
- **restating-docstring** is right about what it reports (58 of 60 do restate), but a docstring is mandatory on every
  field, so for most there is nothing better to say. Whether to change them is a matter of taste, and this is where the
  labels depend most on the reader.

## What was narrowed after round 1

- untyped-annotation: `*args` and `**kwargs`. Round 2 also left out methods named `from_json` or `to_json`; round 3
  does not, as that listed names seen in the sample instead of a cause the code shows.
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

`labelled-samples.jsonl` holds the 630 readings, one a line: rule, repository, round, seed, place in the draw, path,
line, finding, label and reason. The draw is Python's `random.Random(seed).shuffle` of one rule's lines of
`findings.jsonl` in file order, then the first 30 not already read; the seed is 511 in round 1, 512 in round 2 and 513 in round 3.
