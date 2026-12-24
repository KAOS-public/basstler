# Was this experiment run by the rules?

A small program that looks at an experiment's folder and its git history, and says for each
rule whether it holds, what is missing, and where. A run without a written plan or without
its files does not count.

```bash
uvx --from "git+https://github.com/KAOS-public/basstler@experiment/experiment-rules#subdirectory=experiments/experiment-rules" experiment-rules path/to/experiment
```

- `--plan-only` checks only the plan: use it before the first run.
- `--all` shows every problem instead of the first twelve of each rule.
- The exit code is 0 only if every checked rule holds.

It looks at what is **committed**, not at what lies in the folder, and works in any git
repository. It runs the experiment's own counting command, so use it only on experiments whose
code you trust. If a file cannot be read at all, it says which and where, and stops with exit code 1.

## The five steps

1. Write `plan.yaml`, commit and **push** it. Check with `--plan-only`.
2. Make the runs. Each saves a folder under `runs/`. Commit and push each when it ends, good or bad.
   Never squash or rebase them: that loses the proof that the plan came first.
3. Write a command that computes every number from `runs/` and **prints** them as JSON.
   Save what it prints as `results.json`.
4. Write `log.yaml`: what you changed, left out, found and expect.
5. Commit, and run the check.

## One complete example

[`example/`](example) asks whether a noisy distance sensor should be read once or three times.
It holds the plan, 12 real (tiny) runs, the results and the log, committed in this order.

**`plan.yaml`** is never changed after the first run. Every part below is needed.

```yaml
experiment: looking-three-times
problem:
  id: noisy-distance
  text: A distance sensor is noisy, so a gripper sometimes stops too far from the cup.
  who: Anyone who grasps with one cheap distance sensor.
sources:
  - Links to the reports of real failures, and to earlier work.
hypotheses:
  - id: middle-helps
    text: Taking the middle of three looks stops close enough more often than one look.
    refuted_if: Three looks do not stop close enough more often than one look.
solutions:
  - {id: one-look, text: Believe the first sensor value., uses_language_model: false}
  - {id: three-looks, text: Believe the middle of three sensor values., uses_language_model: false}
main_measure:
  id: close_enough            # results.json has a part of this name, with each solution in it
  text: The share of runs that stop less than 1 cm from the cup.
runs:                         # the size: every combination runs once (here 2 x 2 x 3 = 12)
  - {solutions: [one-look, three-looks], cases: [near, far], seeds: [1, 2, 3]}
smallest_effect: With 6 runs for each solution only a very large difference shows.
stopping_rule: Stop after all 12 runs, or when the cost limit is reached.
cost_limit: {amount: 1, unit: seconds of sensing}
results_command: [python, count.py]     # sees this folder only, without README.md
```

`cases: 300` means cases `1` to `300`. For a language model, which has no seed, use the number of
the repeat. Several blocks under `runs` allow a solution that runs on fewer cases. If the
experiment has no robot, say which files do not exist, and why:
`not_saved: {states: There is no simulation., sensor_values: There is no robot.}`

**`runs/one-look-far-2/run.json`**, one folder for each run, never changed after it was committed:

```json
{
 "code_commit": "927dfce662868337aee4b17baf366a1a1c792c72",
 "solution": "one-look", "case": "far", "seed": 2,
 "cost": 0.01,
 "outcome": {"stopped_from_cup": 0.34},
 "files": {
  "states": {"path": "states.jsonl", "sha256": "…"},
  "sensor_values": {"path": "sensor_values.jsonl", "sha256": "…"},
  "decisions": {"path": "decisions.jsonl", "sha256": "…"}
 }
}
```

`code_commit` is the full id of the commit whose code ran (`git rev-parse HEAD`). Runs of a
solution that asks a language model also save `prompt` and `raw_answers`. `decisions` has one JSON
object on each line, with at least `decision` and `because` (the rule, note or earlier case behind
it). The other files may have any format. `runs/` holds nothing but run folders and the files named in
their `run.json`. If saved files contain Windows line ends, put `runs/** -text` into `.gitattributes`
before the first run, or git changes them and the hashes no longer match.

**`results.json`** is what `python count.py` prints. Besides your numbers it holds the main measure
for each solution and `counted_runs`, the sorted names of the run folders that were counted:

```json
{"counted_runs": ["one-look-far-1", "…"], "close_enough": {"one-look": 0.5, "three-looks": 0.8333333333333334}}
```

**`log.yaml`** is only ever added to. A later finding is a new entry, not a changed one.

```yaml
changes: []      # {about: count.py, what: …, reason: …} for each file new or changed after a run
left_out: []     # {solutions: [one-look], cases: [far], seeds: [2], reason: …}
results:
  - {id: five-of-six, text: Three looks were close enough in 5 of 6 runs., experiment: looking-three-times}
evidence:        # verdict: supports, refutes or unclear
  - {id: too-few-runs, result: five-of-six, hypothesis: middle-helps, verdict: unclear}
forecasts:       # a chance from 0 to 1; never counts as evidence
  - {id: three-looks-stay, text: Still better with 100 runs each., solution: three-looks, chance: 0.9, check_on: 2027-03-01}
```

A run that failed for an outside reason keeps its folder and its record, and is listed under
`left_out`. The report then shows its outcome beside the reason.

Earlier versions of the log are read too. If one of them was broken YAML, or an entry had to be corrected
in place, add `{about: log.yaml, what: commit <its full id> …, reason: …}` to `changes`. That version is
then skipped, and the report shows the reason.

## What is checked

| The report says | It holds when |
|---|---|
| The plan is written down and complete | every part is there, is not a placeholder, and fits the others |
| The plan came before the runs, and later changes are listed | each run names a commit made before it, in which the plan was byte for byte the same as now; every file of the folder that is new or different since (except `README.md`, the results and the log) is in `log.yaml` |
| Every counted run saved everything, and its files are unchanged | all files are there and match their hashes; no other file lies under `runs/`; each decision says what is behind it |
| No run is missing, doubled, changed or removed | the runs are exactly the planned ones or left out with a reason; no run ever committed is gone or different; the experiment has no plan in another folder, now or earlier; the cost limit was kept |
| Every number in the results comes out of the runs again | in a copy of the folder without the results, the command gives the committed numbers, gives the same bytes twice, and does *not* give them when the runs are taken away |
| Every finding is linked, and none replaced an earlier one | no link leads nowhere; each hypothesis has evidence; no earlier entry of the log is gone |

## What it cannot see

- Whether the texts are true, the problem is real, the rivals were treated fairly and the reasons are
  good. That is for people and judges.
- Runs that were made up, or never committed; a plan changed before anything was committed; a
  history rewritten before it was pushed. Pushing at once, and a judge who repeats some runs, help.
- Runs on a branch that was not merged.
- Changes to code outside the folder. The counting command cannot use such code, but the runs can;
  their `code_commit` says which version ran.
- Whether the counting command counts *well*. It has to be repeatable and to fail or differ without the
  runs, but a program that prints fixed numbers can get past that. Read it.
- Whether a cost of 0 is true, or what is in the saved files, apart from the decisions.

Links (symbolic links) are treated as missing files, because what they lead to can change unseen.

## Changing this program

`uv run pytest` in this folder. The tests in `tests/test_dishonest_experiment.py` are attempts to
cheat; add one for every new trick. [`JUDGE.md`](JUDGE.md) holds the report of an independent judge, and
[`FINISHED_EXPERIMENTS.md`](FINISHED_EXPERIMENTS.md) what two older experiments would fail.
