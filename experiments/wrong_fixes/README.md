# Experiment: conditions written before the fix

`PROTOCOL.md` says what was asked and how, and was pushed before any arm ran. `RESULTS.md` says what came out.

| path | what it is |
|---|---|
| `cases/` | each problem report and the fix under judgment; after the runs also the project's own fix and new tests |
| `prompts/` | the instructions of each arm |
| `data/` | the cases, the runs, and after the runs the draw, the labels and the results |
| `runs/` | what each reader was given, wrote and did, added after the runs |
| `refusal_inputs/` | the inputs on which a judge refused a fix labelled right |
| `*.py` | the scripts |

## Recomputing the results

| numbers | script | needs Docker |
|---|---|---|
| decisions, shares, intervals, paired tests (`data/score.txt`) | `score` | no |
| tokens, time, minutes to read, the larger check (`data/summary.txt`) | `summarize_costs` | no |
| what the program found for each condition | `check_conditions C` | yes |
| the conditions on the project's own and up to 20 published fixes of each task | `check_published_fixes <datasets> C` | yes |
| the refused right fixes against the project's own | `check_refusal_inputs` | yes |

`runs/<run>/transcript.json` holds everything a reader said, did and got back, without the general system text of the tool and with paths of the machine removed. `data/run_costs.json` lists, for each run, the actions that were read by hand to check blindness.

## Running the scripts

They need Docker, Python 3.12 or later, `duckdb`, and `packages/core` of this repository. Run them from `experiments/` as `python -m wrong_fixes.<script>`. Each script's first lines say how to call it. Their tests are in `test_support/test_wrong_fixes_experiment.py`.

## Where the material comes from

The problem reports, fixes and tests under `cases/` come from the datasets `nebius/SWE-rebench-leaderboard` and `nebius/SWE-rebench-leaderboard-trajectories` (CC-BY-4.0), shortened as the protocol says. The code in them belongs to the open-source projects named in `data/cases.json` and keeps their licences.
