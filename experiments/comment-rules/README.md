# Checkers for what a reviewer keeps correcting by hand

Eight rules were each given a checker, and one of them a fix. This directory holds the measurements: how often each
checker speaks, how often it is right, what its fix does, and whether one sentence in the instructions would do the
same. `report.html` is the short version.

## The rules

The checkers are in `packages/rules/src/basstler/code_rules/`, and `basstler code-rules check` runs them.

| Rule | What it reports |
|---|---|
| `mechanism-word-name` | a name with a word such as `cached`, `wrapper` or `helper`, unless its class has the word too |
| `method-ignores-self` | a method that never uses `self` and reads one other object of the repository |
| `primitive-for-concept` | a `str`, `int` or `float` named like a class of the repository, or used as a path |
| `abbreviated-name` | a name with a word listed in `templates/abbreviations.json`, outside the tests |
| `hand-written-conversion` | a function that repeats two or more field names of a class as dictionary keys |
| `value-stored-twice` | a field or parameter beside an object that already requires the same value |
| `nested-main-branch` | main work nested in a condition whose other case only leaves (**has a fix**) |
| `forwarding-method` | a function that only hands its own parameters to one other call |

The first two come from the experiment before this one and were narrowed as its README says. The four others of that
experiment are gone, with their tests. *Which two were to be kept was not written down: these two are an assumption.*

## Words

- **Finding**: one place a checker reports.
- **Accepted**: the reader says the finding is right *and* the change is worth making.
- **Author**: the AI agent that wrote the checkers and read every finding drawn, with the rest of the project at hand.
  No person has judged the findings yet.
- **Sonnet**: a model that reads the same findings and sees only the rule and the code.
- **Ready**: each reader accepts at least 8 of 10 of the last sample.

## Results

Findings are counted in 993,098 lines of thirteen projects. For a rule changed after its first draw, the accepted
columns show the fresh sample, with the first one in brackets.

| Rule | Findings (per 1,000 lines) | In this repository | Author accepts | Sonnet accepts | Same answer | Ready |
|---|---|---|---|---|---|---|
| `abbreviated-name` | 10,182 (10.25) | 3 | 27 of 30 (24) | 25 of 30 (23) | 26 of 30 (29) | yes |
| `nested-main-branch` | 372 (0.37) | 0 | 24 of 30 (22) | 24 of 30 (27) | 24 of 30 (23) | yes, just |
| `value-stored-twice` | 69 (0.07) | 6 | 13 of 30 (21) | 9 of 30 (11) | 26 of 30 (20) | no |
| `primitive-for-concept` | 550 (0.55) | 123 | 8 of 30 | 9 of 30 | 27 of 30 | no |
| `mechanism-word-name` | 71 (0.07) | 3 | 9 of 30 | 9 of 30 | 30 of 30 | no |
| `method-ignores-self` | 70 (0.07) | 5 | 6 of 30 | 2 of 30 | 26 of 30 | no |
| `forwarding-method` | 217 (0.22) | 5 | 6 of 30 | 2 of 30 | 24 of 30 | no |
| `hand-written-conversion` | 63 (0.06) | 3 | 6 of 30 | 1 of 30 | 23 of 30 | no |

### Why six rules are not ready

- `value-stored-twice`: the object beside it often holds *another* value under the same name, such as the options of
  the whole run beside the options of one module.
- `primitive-for-concept`: a class with the same name often means something else, such as a setting called `URL`.
- `mechanism-word-name`: sometimes the wrapper, or the cache, is the very thing the name is about.
- `method-ignores-self`: most of these methods are called by name by a framework, or belong where they are.
- `forwarding-method`: most hide a private object on purpose, or give a method that a framework calls.
- `hand-written-conversion`: most write a format of their own, with changed values, which no general tool writes.

### The fix of `nested-main-branch`

It turns the condition round and leaves first. It keeps behaviour: the same code runs in the same cases.

171 places were fixed in nine projects. No test fails with the fixes that passed without them.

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
| tox | 28 | 17 failed, 5930 passed, 141 skipped, 3 errors |

The failing tests fail without the fixes too; many need a service or a tool this machine lacks. cibuildwheel, dvc and
mypy joined later and were not fixed.

`forwarding-method` has no fix: a caller outside the repository may use the method, so removing it cannot be proven
safe.

### Past pull requests

Of 20 pull requests, `primitive-for-concept` spoke in 7, with 34 findings. In 5 of them the reviewer then asked for
the same thing on the very same line, 7 lines in all. 20 of the 34 findings were gone when the pull request was
merged. In all five, `AGENTS.md` already asked for the most specific type; its sentence against
primitives was there in only one, #439. `mechanism-word-name` spoke once, and the reviewer did not ask for it. The six other rules found nothing.

### One sentence instead of a checker

Answers of ten that break the rule, as the checker counts them:

| Rule | No instructions | This project's instructions | With the sentence added |
|---|---|---|---|
| `abbreviated-name` | 7 (14 violations) | 0 | 0 |
| `nested-main-branch` | 0 | 0 | 0 |
| `primitive-for-concept`, class shown | 0 | 0 | 0 |
| `primitive-for-concept`, class not shown | 8 (15 violations) | 0 | 0 |

For small tasks the instructions are enough. The past pull requests above suggest that long work is different, which
these tasks do not test. The model never
nested its main work, even without instructions, so that task says nothing for or against the sentence. The checker
does not know every abbreviation, so the 0 means "none it knows".

### What other tools already do

pylint's `no-self-use` and ruff's `PLR6301` each reported all 30 findings of `method-ignores-self`. Apart from
chance hits, neither tool says at the findings of the seven other rules what the rule says. A type checker does not either: none
of these is a type error. (That last sentence is a judgement; no type checker was run.)


## How it was measured

1. **Projects.** `data/projects.json` lists thirteen projects, each at one commit: this repository and twelve public
   ones. The last four were added after the first draw, because some rules had too few findings left to draw from.
2. **Findings.** `survey_projects.py` runs every checker on every project.
3. **Draws.** `draw_samples.py` draws at random with a fixed seed. The projects take turns, so a big one does not fill
   the sample, and no finding is drawn twice.
4. **Changes after a draw.** Three rules were changed once after the first draw, and a fresh sample was drawn after it:
   `abbreviated-name` (no longer reads `req`), `value-stored-twice` (skips typed dictionaries and nested objects of the
   same class) and `nested-main-branch` (skips long negated conditions and small side steps). No rule was changed
   again. The second draws of `mechanism-word-name` and `hand-written-conversion` fill up their first, which had fewer
   than 30 findings; the rules are the same.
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
