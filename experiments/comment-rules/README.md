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
- **Author**: who wrote the checkers and read every finding drawn, with the rest of the project at hand.
- **Sonnet**: a model that reads the same findings and sees only the rule and the code.
- **Ready**: both readers accept at least 8 of 10.

## Results

@RESULTS@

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
