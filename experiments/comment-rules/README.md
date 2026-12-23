# Checkers for what a reviewer keeps correcting by hand

Eight rules were each given a checker, and one of them a fix. This directory holds the measurements: how often each
checker speaks, how often it is right, what its fix does, and whether one sentence in the instructions would do the
same. `report.html` is the short version. A second reader judged the first version of all this: its report is in
[`judge/`](judge/), and [what changed because of it](#corrections-after-the-judge) is below.

## What to keep

| Rule | Advice |
|---|---|
| `abbreviated-name` | **Keep for basstler only.** Other projects use most of these short forms on purpose. |
| `nested-main-branch` | **Keep, with its fix**, which is corrected. |
| `primitive-for-concept` | **Keep for basstler only, narrowed** to branches, commits, repositories and accounts. |
| `value-stored-twice`, `mechanism-word-name`, `method-ignores-self`, `forwarding-method`, `hand-written-conversion` | **Drop.** Their code stays until the user has decided. |

## The rules

The checkers are in `packages/rules/src/basstler/code_rules/`, and `basstler code-rules check` runs them.

| Rule | What it reports |
|---|---|
| `mechanism-word-name` | a name with a word such as `cached`, `wrapper` or `helper`, unless its class has the word too |
| `method-ignores-self` | a method that never uses `self` and reads one other object of the repository |
| `primitive-for-concept` | a `str` named `branch`, `commit`, `repository` or `account`, where a class of that name exists |
| `abbreviated-name` | a name with a word listed in `templates/abbreviations.json`, outside the tests |
| `hand-written-conversion` | a function that repeats two or more field names of a class as dictionary keys |
| `value-stored-twice` | a field or parameter beside an object that already requires the same value |
| `nested-main-branch` | main work nested in a condition whose other case only leaves (**has a fix**) |
| `forwarding-method` | a function that only hands its own parameters to one other call |

The first two come from the experiment before this one and were narrowed as its README says. The four others of that
experiment are gone, with their tests. The user confirmed on 22 December that these two were the ones to take over.

## Words

- **Finding**: one place a checker reports.
- **Accepted**: the reader says the finding breaks the rule *and* the change is worth making in a project that keeps the
  rule. It does not say that a project without the rule would want the change.
- **Author**: the AI agent that wrote the checkers and read every finding drawn, with the rest of the project at hand.
  No person has judged the findings yet.
- **Sonnet**: a model that reads the same findings and sees only the rule and the code.
- **Judge**: a third reader, also an AI, that did not write the checkers. It drew its own findings.
- **Over the bar**: author and Sonnet each accept at least 8 of 10 of the last sample.

## Results

Findings are counted in 993,098 lines of thirteen projects. For a rule changed after its first draw, the accepted
columns show the fresh sample, with the first one in brackets.

| Rule | Findings (per 1,000 lines) | In this repository | Author accepts | Sonnet accepts | Same answer | Over the bar |
|---|---|---|---|---|---|---|
| `abbreviated-name` | 9,814 (9.88) | 3 | 27 of 29 (24 of 30) | 25 of 29 (23 of 30) | 25 of 29 (29 of 30) | yes |
| `nested-main-branch` | 372 (0.37) | 0 | 24 of 30 (22) | 24 of 30 (27) | 24 of 30 (23) | yes, just |
| `primitive-for-concept` | 81 (0.08) | 79 | 24 of 30 (8) | 25 of 30 (9) | 29 of 30 (27) | yes, just |
| `value-stored-twice` | 69 (0.07) | 6 | 13 of 30 (21) | 9 of 30 (11) | 26 of 30 (20) | no |
| `mechanism-word-name` | 71 (0.07) | 3 | 9 of 30 | 9 of 30 | 30 of 30 | no |
| `method-ignores-self` | 69 (0.07) | 5 | 6 of 30 | 2 of 30 | 26 of 30 | no |
| `forwarding-method` | 216 (0.22) | 5 | 6 of 30 | 2 of 30 | 24 of 30 | no |
| `hand-written-conversion` | 63 (0.06) | 3 | 6 of 30 | 1 of 30 | 23 of 30 | no |

One finding of the last `abbreviated-name` sample turned out to be test code, which the checker now leaves alone; both
readers had rejected it, and it is not counted. These shares are averages over projects, not over findings: the
projects take turns in a sample, so mypy has 47% of the abbreviations but 2 of the 30 drawn. And 24 of 30 is a rough
number: the true share is probably between 62% and 91%.

### Two standards

The judge drew findings that no one had seen before, and asked two questions of each. The narrowed
`primitive-for-concept` is newer than the judge's report, so its row shows the wide version.

| Rule | It breaks basstler's own rule | A careful maintainer elsewhere would thank you |
|---|---|---|
| `abbreviated-name` | 18 of 25 (72%) | 2 of 25 (8%) |
| `nested-main-branch` | 25 of 25 | 13 of 25 (52%) |
| `primitive-for-concept`, before it was narrowed | 5 of 15 (33%) | 2 of 15 (13%) |

The narrowed `primitive-for-concept` speaks twice in the twelve other projects, both times wrongly: in mypy, `Branch` is
a step of compiled code.

### Why five rules are not over the bar

- `value-stored-twice`: the object beside it often holds *another* value under the same name, such as the options of
  the whole run beside the options of one module.
- `mechanism-word-name`: sometimes the wrapper, or the cache, is the very thing the name is about.
- `method-ignores-self`: most of these methods are called by name by a framework, or belong where they are.
- `forwarding-method`: most hide a private object on purpose, or give a method that a framework calls.
- `hand-written-conversion`: most write a format of their own, with changed values, which no general tool writes.

### The fix of `nested-main-branch`

It turns the condition round and leaves first, so the same code runs in the same cases. It refuses to write a file that
would no longer parse, and leaves a condition to a person when its line has a comment for a tool, such as
`# pragma: no cover`: that is so at 3 of the 372 findings.

169 places were fixed in nine projects. No test fails with the fixes that passed without them.

| Project | Fixed | Tests, the same before and after |
|---|---|---|
| nox | 1 | 2 failed, 1157 passed, 51 skipped, 1 xpassed |
| pip-audit | 1 | 1 failed, 240 passed |
| mkdocs | 11 | 2 failed, 721 passed, 4 skipped, 1 error, 361 subtests passed |
| copier | 2 | 1459 passed, 31 skipped, 5 xfailed |
| hatch | 13 | 2631 passed, 42 skipped, 22 errors |
| briefcase | 13 | 4572 passed, 72 skipped |
| pdm | 16 | 12 failed, 2096 passed, 22 skipped |
| mitmproxy | 86 | 1 failed, 2060 passed, 4 skipped |
| tox | 26 | 17 failed, 5930 passed, 141 skipped, 3 errors |

The failing tests fail without the fixes too; many need a service or a tool this machine lacks. cibuildwheel, dvc and
mypy joined later and were not fixed here. The judge fixed all three with the first version: the unit tests of
cibuildwheel and dvc gave the same result before and after, and mypy's were not run. The fix also gives the same result
on all 33 small programs the judge wrote for it; before the correction it broke three.

**In another project, apply this one rule only.** `basstler code-rules fix` applies every fix basstler has, and some add
`import basstler` to the files. It cannot be told one rule today; `scripts/fix_project.py` can (`--rule`).

`forwarding-method` has no fix: a caller outside the repository may use the method, so removing it cannot be proven
safe.

### Past pull requests

Of 20 pull requests, the narrowed `primitive-for-concept` spoke in 4, with 29 findings; 27 of them are in two pull
requests, #408 and #407. In all 4 the reviewer then asked for the same thing on the very same line, 6 lines in all, and
19 of the 29 findings were gone when the pull request was merged. The wide version had spoken in 7, with 34
findings, and had one such line more, in #439. In all five pull requests with such a line, `AGENTS.md` already asked for
the most specific type. `mechanism-word-name` spoke once, and the reviewer did not ask for it. The six other rules found nothing.

This is not a blind test. The rules were written from what this reviewer asks for, and then tried on the same
reviewer's pull requests. It also counts only what a checker said, not what it missed: in #408 the reviewer asked for
better types at other lines too.

### One sentence instead of a checker

Answers of ten that break the rule, as the checker counts them:

| Rule | No instructions | This project's instructions | With the sentence added |
|---|---|---|---|
| `abbreviated-name` | 7 (14 violations) | 0 | 0 |
| `nested-main-branch` | 0 | 0 | 0 |
| `primitive-for-concept`, class shown | 0 | 0 | 0 |
| `primitive-for-concept`, class not shown | 8 (15 violations) | 0 | 0 |

Only two rows measure anything: the abbreviations and the class that is not shown. In the two others the model broke
nothing even without instructions. In those two, the project's instructions as a whole were enough for a small task.
The added sentence shows nothing, because there was nothing left to improve. It is one model, one try for each task, and
small new files; the past pull requests suggest that long work is different, which these tasks do not test. The checker
does not know every abbreviation, so the 0 means "none it knows". The wide `primitive-for-concept` counted these answers.

### What other tools already do

pylint's `no-self-use` and ruff's `PLR6301` each reported all 30 findings of `method-ignores-self`. Apart from
chance hits, neither tool says at the findings of the seven other rules what the rule says. A type checker does not either: none
of these is a type error. (That last sentence is a judgement; no type checker was run.)


## Corrections after the judge

The judge read everything at commit `36f06de45`. Each point was checked against the data; the scripts of
[`judge/scripts/`](judge/scripts) that count were run again and give the numbers it reports.

**Accepted, and corrected in the code**

- *The fix could write code that does not parse*, when a `not` condition spans lines. The brackets now stay, and so do
  comments inside the condition. A fix whose result does not parse is refused, whatever the rule.
- *A `# pragma: no cover` moved with the condition.* Such a place is now reported but left to a person.
- *`unit_test/` was not seen as tests*, and a clone below a folder named `test` would have been all tests. The words of the
  path inside the repository now decide, so `unit_test`, `test-data` and `orders_test.py` count. This removes 368
  abbreviations (280 of them in cibuildwheel's `unit_test/`, 87 in mypy's `test-data/`), one `forwarding-method` and one
  `method-ignores-self`.
- *`primitive-for-concept` named the wrong class* in 2 of the 7 lines, and for every `commit`. Its message now says that a
  class of that name exists and leaves the choice open. It no longer says "the part of it that it holds".
- *A thread pool caught parse errors without saying so.* It is now a class of its own that says what it is for.

**Accepted, and corrected in this text**

- *The bar of 8 in 10 is not shown to be older than the counting.* It was part of the task, before any code was
  written. But the repository first mentions it after the verdicts, so a reader cannot check that.
- *The samples are balanced by project*, so a share accepted is not a share of all findings, and 24 of 30 is a rough number.
- *The author's acceptance is generous.* It answers whether basstler's rule is broken. For another project the judge's
  stricter question counts, and there abbreviations fail: 65% of them are common short forms such as `env` or `args`, 55%
  are also in the name of a class of that project, and only the 51% that are local variables are clearly safe to rename.
- *The fix writes many `if not (...)` lines*, 94 in twelve projects by the judge's count. They are correct, but a person
  would turn some of them round.
- *The pull requests are no blind test*, and *two of the four writing tasks measure nothing.*
- *`basstler code-rules fix` applies every fix.* See the warning above.
- *`value-stored-twice` is not worth narrowing.* It would need the code of every caller, for about 25 findings in a million
  lines. The untidy places the judge found in its code are left as they are, since the advice is to drop it.

**Answered differently**

- *About 70% of the narrowed `primitive-for-concept` would be accepted*, from 12 read. In the fresh sample of 30 it is 80%
  (author) and 83% (Sonnet). The judge's number is not refuted: both samples are small, and these two readers also accept
  the cheap change, calling the text `branch_name`. The count is the judge's: 81 findings, 79 in this repository.
- *Only findings of about nine lines or more should be reported by `nested-main-branch`.* Not done. The judge says itself
  that size was part of its judging, and a changed rule would need another sample.
- *Two lines of `test_instructions.py` break a rule on reading text.* True, but they are older than this branch, which
  does not touch them.

## How it was measured

1. **Projects.** `data/projects.json` lists thirteen projects, each at one commit: this repository and twelve public
   ones. The last four were added after the first draw, because some rules had too few findings left to draw from.
2. **Findings.** `survey_projects.py` runs every checker on every project.
3. **Draws.** `draw_samples.py` draws at random with a fixed seed. The projects take turns, so a big one does not fill
   the sample, and no finding is drawn twice.
4. **Changes after a draw.** Four rules were changed once after the first draw, and a fresh sample was drawn after it:
   `abbreviated-name` (no longer reads `req`), `value-stored-twice` (skips typed dictionaries and nested objects of the
   same class), `nested-main-branch` (skips long negated conditions and small side steps) and, after the judge,
   `primitive-for-concept` (four names only). No rule was changed again. What counts as a test was corrected for all.
   The second draws of `mechanism-word-name` and `hand-written-conversion` fill up their first, which had fewer than 30
   findings; the rules are the same.
5. **Readers.** The author read each sample before the model did. `ask_reader.py` asks the model.
6. **Fix.** `fix_project.py` fixes every finding of `nested-main-branch` in a clone. The clone's own tests ran before
   and after, two at a time, without the services some of them need.
7. **Past pull requests.** `check_pull_requests.py` runs the checkers on the lines that the 20 most recently updated
   merged pull requests with a review had added when they were first reviewed. `data/review_requests.jsonl` lists the
   lines where the reviewer then asked for what the rule says; the author compared them by hand.
8. **The sentence instead.** `write_rival_tasks.py` gives a model ten small tasks per rule under three kinds of
   instructions: none, this project's, and this project's with one sentence added.
9. **Other tools.** `ask_other_tools.py` runs ruff and pylint, with every rule they have switched on, on the files of
   the findings drawn, and keeps what they say at the same line.

## What to keep in mind

- The author wrote the checkers and knew what they look for. Sonnet's column is the stricter test.
- This repository's rules are stricter than those of the other projects. Its own code is mostly clean, because a
  reviewer asked for the same things before.
- After the change, `value-stored-twice` had few findings left outside one project, mypy, so its second sample says
  how it does on mypy.
- In the last sample of `primitive-for-concept`, 28 of 30 findings are from this repository, and several are about the
  same class. Two of the author's six rejections are of mypy, four of names that a command or a payload fixes.
- The project's instructions already say a form of the three sentences tried, so "sentence added" repeats them.
- All rules were built first and then measured together, not one after the other.

## Do it again

`<clones>` is a directory for the projects' clones.

```bash
cd experiments/comment-rules/scripts
python count_results.py                             # every number above, from data/
python survey_projects.py <clones>                  # counts and findings
python draw_samples.py <clones> <rule> --draw 2     # a sample
python ask_reader.py                                # the model's verdicts
python fix_project.py <clones>/<project>            # the fix, in place
python check_pull_requests.py <clone of basstler>   # past pull requests
python write_rival_tasks.py                         # the writing tasks
python ask_other_tools.py <clones>                  # ruff and pylint
```
