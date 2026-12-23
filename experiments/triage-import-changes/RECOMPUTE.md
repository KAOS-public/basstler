# How to recompute the numbers


`<python>` is the Python of the state measured: check out `14d07201b`, `30df858f0`, `482280e8e`
or `2d349871a`, and run `uv sync` there. Results are in `results/`.

- Written cases: `<python> measure_cases.py`. The cases are in `cases/`; those of the two judges also
  run the code before and after, and all 72 print something different.
- Planted edits: `<python> measure_planted.py <edits> <projects>`. The edits are
  `git show 072d34c25:experiments/harmless_edits/data/planted_edits.json`. `<projects>` holds clones
  named as in the edits, at the `landed_commit` that `sample.json` beside it gives.
- Pull requests: `<python> measure_pull_requests.py <full clone> results/pull-requests-<state>.json`,
  then `python compare_states.py pull-requests`. `pull-requests.tsv` lists the commits compared. With both
  commits only the 6 pull requests in which main calls a file mechanical were run again.
- Single commits: the same script with `commits.tsv` as a third argument, then `compare_states.py
  commits`. The list and the results hold the 76 commits in which main calls a file mechanical;
  only those were run in the other
  states, taking for granted that they call nothing mechanical that main does not (true on all 139
  pull requests). All 1249 come from
  `git log --reverse --no-merges --diff-filter=MR --format='%P %H' 14d07201b -- '*.py' |
  awk 'NF==2{print NR"\t"$1"\t"$2}'`.
- The milder form: `python measure_late_reading.py measure_cases.py`.
