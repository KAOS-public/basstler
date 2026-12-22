# What can this change break?

The smallest useful version of application A in `experiments/code-questions/README.md`:
a record of which functions each test runs, and a report that uses it.

```bash
# Once per base commit, about as long as running every suite.
python -m basstler.change_impact record <commit> --output record.json
# In seconds. --trial also applies the change to the base in a throwaway copy, runs the
# tests it can affect there and prints those that now fail; quick runs only the tests that
# run a changed function, in a minute or so, and proves nothing about the others.
python -m basstler.change_impact report <base> <head> --record record.json [--trial full|quick]
```

## How it answers

- **A changed body:** the tests that ran the function, read its file, or left an
  incomplete record. A shared fixture counts for every test using it, and what loading a
  suite runs counts for all its tests.
- **A changed name, signature, class, module-level code or file that is not Python:** the
  record cannot answer. The report says so, and a trial runs every test of each suite that
  can import the file. For a file that is not Python, it runs the suites basstler's own
  choice names (`basstler.affected_tests`).
- **A test the record lacks** always runs in a trial.

## The parts

All are in `packages/review-triage/src/basstler/change_impact/`.

| Module | Holds |
|---|---|
| `run_recorder.py` | What runs inside every process of a suite; standard library alone |
| `recorded_run.py` | The record, and the probed run built on `affected_tests.SuiteRun` |
| `code_changes.py` | What changed in a file, and whether the record can answer for it |
| `impact_report.py` | The report and the tests to run |
| `change_trial.py` | Change, run, compare. It knows nothing of tests: another run, such as a simulation, implements `Trial` |
| `suite_trial.py` | The `Trial` that runs the suites |

## What it cannot see

- Results a test takes from a cache an earlier test of the same process filled.
- An interpreter outside the suite's environment, started by a shell script.
- Files read by programs that are not Python, such as git. Suites that read the repository
  through git are not added for that reason alone.
- Changed documentation strings and added imports, which are not reported as changes.
- Anything no test checks.
