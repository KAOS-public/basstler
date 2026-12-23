# Two pull requests, played by hand

Both were chosen by a rule before any of their review comments was read: not among the 232 counted, 4 to 12 comments on
Python files, 80 to 260 lines added, first one found in the order of the seed (20261223). The code is the one at the first
review comment. The model that wrote this page played every part.

- **A**: [pytest 13253](https://github.com/pytest-dev/pytest/pull/13253), a new option `--disable-plugin-autoload`.
- **B**: [this repository, 136](https://github.com/KAOS-public/basstler/pull/136), a failed read of GitHub is asked again.

## Step 1: what a second look by the author would find

Written and committed **before the review comments of A and B were opened**.

### A

1. `testing/test_config.py`: `assert has_loaded == bool(enable) or not disable` means "(equal) or (not disabled)". When
   nothing is disabled, the check passes whatever the code does.
2. `src/_pytest/config/__init__.py`: the import for type checking names `_pytest.assertions.rewrite`. The module is
   `_pytest.assertion.rewrite`.
3. `doc/en/how-to/plugins.rst`: `-p NAME,NAME2` is shown, but the code gives the whole text to one import. It should be
   `-p NAME -p NAME2`.
4. `src/_pytest/config/__init__.py`: "is loading switched off?" is worked out in two places, from the variable and the option.
   One place would do.
5. `src/_pytest/config/__init__.py`: the comment "only plugins in PYTEST_PLUGINS are loaded" leaves out `-p`.
6. `testing/test_config.py` and `test_assertion.py`: comments that end in "????", "idk", "I *think* it's true".

### B

1. `tests/github/test_client.py`: no test notices when the wait between two attempts is left out.
2. `src/basstler/github/client.py`: `is_server_error` compares numbers; Python's `HTTPStatus` has `is_server_error` since 3.12.
3. `src/basstler/github/client.py`: a connection that breaks or times out is not asked again, only an answer of 500 or more.
4. `src/basstler/github/client.py`: 3 retries, 1 second and factor 2 come without a reason.

## Step 2: what the reviewers wrote

Opened after step 1 was committed.

### A

| The reviewers' point | Did step 1 have it? |
|---|---|
| Put brackets into the check in `test_config.py` | yes, point 1. The merged version has them, and only since then does the check work |
| A full stop is missing in a help text | no |
| Split a long test into two | no |
| Why one plugin has two names in a test | no |

Merged as they were and **put right three months later** (the archive shows only line comments on Python files, so somebody may have
raised them elsewhere):

- point 2, the wrong import (merged 1 March 2025, corrected 2 June 2025);
- point 3, the wrong example `-p NAME,NAME2` (corrected 17 June 2025 and 17 January 2026).

A warning: pytest is well known, and these corrections are older than the model. It may remember them. So A shows the form, not the
strength.

### B

| The reviewer's point | Did step 1 have it? |
|---|---|
| Is `>=` always right for a server error? | yes, point 2 |
| Use the type for a length of time | no |
| Six comments: the same request text is typed again and again in the tests | no |

Point 3 was no secret: the description of the pull request says that a call without an answer is not tried again. No line comment took it up. Five
weeks later such a call stopped a whole build of the site, and the commit of 11 December 2026 makes these reads try again too. Point 1 is still
open today (step 3). B is newer than the model's training, so it cannot remember it.

**Score**: step 1 had 2 of the reviewers' 12 comments. It also had two mistakes (A) and one known gap (B) that passed review and were
corrected later.

## Step 3: break each new line, see whether a test notices

Every break was made by hand on the code at the first review comment, one at a time, and the tests of the changed files that touch it were
run: 27 tests for A, 28 for B.

### A

| Break | Tests that fail |
|---|---|
| The option is ignored when plugins are loaded | 8 |
| Plugins are never loaded by themselves | 5 |
| The option is ignored when plugins are marked for rewriting | **none** |
| Marking no longer stops early | **none** (perhaps harmless: only extra work) |

### B

| Break | Tests that fail |
|---|---|
| No wait between two attempts | **none** |
| Status 500 no longer counts as a server error | 1 |
| Every refusal counts as a server error | 1 |
| Pages are read without a second attempt | 1 |
| One attempt too few | 2 |
| The wait does not grow | 1 |
| 30 attempts by default instead of 3 | **none** (a choice, not a mistake) |

The first one still holds: on the main branch of 23 December 2026 the line that waits can be deleted and all 65 tests of the file
pass.

## Step 4: the choices nobody asked for, as the author could have written them

### A

> Asked for: an option that does what the variable `PYTEST_DISABLE_PLUGIN_AUTOLOAD` does.
> My choice: either of the two switches loading off; the option cannot switch it back on.
> Left out: with loading off, a plugin must be named by its module, not by its short name. I found no name that works for both.

This would have met one of the reviewers' four points (the two names).

### B

> Asked for: one server error must not stop the build of the site.
> My choice: only reads are tried again, 3 times, after 1, 2 and 4 seconds. The numbers are a guess.
> Left out: a broken connection still fails at once.

This would have met none of the reviewer's eight comments. Worse for the idea: the real description of B already had such a part, with the broken
connection in it. It was written down, nobody took it up, and it broke five weeks later.
