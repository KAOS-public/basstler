# The rule checks in CI: report

An independent judge agrees, and found why the check is silent: see [JUDGE.md](JUDGE.md).

**Recommendation: do not land it now, and drop form B.** Form A works and is fast, but on 38 fresh pull requests neither form
reported anything. So nothing was accused wrongly, and nothing useful was found either.

## Problem

About 17 rules of AGENTS.md have a checker, a script that finds code breaking the rule. The checkers run only in the local
commit hook. CI, GitHub's automatic run on a pull request, does not run them, so a pull request made without the hook can
break a checked rule and still be green.

## Idea

Run the existing checkers in CI and report only what the pull request adds. Two ways were compared:

- **A, changed lines.** `basstler code-rules check` gets an option `--since <commit>` and reports the places that break a rule and
  touch a line changed since that commit. CI would run it as one more step of the existing lint job.
- **B, comparison.** The places that break a rule before and after are matched; those without a counterpart are reported. This is the
  tool of `experiment/debt-only-falls`, limited to rules with a checker.

## Try it

    .venv/bin/basstler code-rules check --since origin/main

## Result

The sample is the 38 merged pull requests from #561 to #630 that change Python. #597, #614 and #633 are left out: they only
carry others.

| Success number | A | B |
|---|---|---|
| 1. At most 5% failed wrongly | **met**, 0 of 38 | **met**, 0 of 38 |
| 2. Half the reports worth fixing | **not shown**, 0 reports | **not shown**, 0 reports |
| 3. Every difference named | **met**, there is none | **met**, there is none |
| 4. Median under 60 seconds | **met**, 6.0 s, slowest 24.0 s | **met**, 8.9 s, slowest 42.7 s |
| 5. At most 200 added lines | **met**, exactly 200 | not counted; its comparison is 2,665 lines |

- **Number 1 is weak evidence**: a check that says nothing cannot accuse wrongly.
- **Number 2 was never tested.** With no report, no blind reader was asked.
- **Number 4** was timed on a shared four-core machine with a load of about 7.5.

**Can the runs speak at all?** Four lines that break a rule were planted in each of eight of these pull requests. Both forms found the
same three each time (24 of 32). Both missed `print(str(PlantedPath("a/b")))`, a path turned into text. That is a gap in the
checker, or in how the line was planted; it was not looked into. So silence means "the checkers found nothing", not "no rule is
broken".

**Older pull requests**, used while building, count for nothing above. Of 37 between #505 and #560, A reported 42 places in 8, B 29 in 6.
All 8 lie between #505 and #533; the 20 of #534 and later gave none. Nobody judged whether these reports are right. B
reported nothing A did not. Only A reported 13:

- 12 functions without a docstring: 8 in #508, 2 in #505, 1 each in #506 and #527. B leaves out methods, because it must not import
  the code of another commit.
- 1 path turned into text, in #526.

## What it does not do

- **The workflow never ran on GitHub.** Its command was run word for word on this machine.
- **It would only report**, not fail, like the lint job's step for `krrood check`. It adds no job and no run, and the Actions budget is
  unchanged. 29 recent lint jobs took 37 to 68 seconds, of the five minutes allowed.
- **Very large pull requests get no answer.** #523 (813 files) was stopped after about ten minutes; the step stops after two.
- It was measured with the checkers of #634, which is not merged yet and contains #611. The rules' texts are the same for all 38.
- Why the reports stop after #533 is not known.

## If it is wanted later

Once #634 is merged, two small pull requests:

1. The `--since` option with its tests: 161 added lines.
2. The step in `tests.yml`, only reporting, with the test that it skips the test data: 39 added lines.

A merged pull request that breaks a checked rule, or contributors who work without the hook, would be a reason to do it.

## Recompute

`.venv/bin/python experiments/rules-in-ci/measure/counts.py` prints the counts and times from `data/`. `data/fresh.txt` lists base and
head of each pull request; `measure/replay.py` and `measure/planted.py` made the data. Deviations: `PROTOCOL.md`.
