# Experiment: conditions written before the fix

`PROTOCOL.md` says what was asked and how, and was pushed before any arm ran.

| path | what it is |
|---|---|
| `cases/` | each problem report and the fix under judgment; after the runs also the project's own fix and new tests |
| `prompts/` | the instructions of each arm |
| `data/` | the cases, the runs, and after the runs the draw, the labels and the results |
| `runs/` | what each reader was given, wrote and did, added after the runs |
| `*.py` | the scripts |

## Running the scripts

They need Docker, Python 3.12 or later, `duckdb`, and `packages/core` of this repository. Run them from `experiments/` as `python -m wrong_fixes.<script>`. Each script's first lines say how to call it. Their tests are in `test_support/test_wrong_fixes_experiment.py`.

## Where the material comes from

The problem reports, fixes and tests under `cases/` come from the datasets `nebius/SWE-rebench-leaderboard` and `nebius/SWE-rebench-leaderboard-trajectories` (CC-BY-4.0), shortened as the protocol says. The code in them belongs to the open-source projects named in `data/cases.json` and keeps their licences.
