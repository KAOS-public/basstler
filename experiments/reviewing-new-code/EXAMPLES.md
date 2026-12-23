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
