# Statement alarm: do statements warn about faults that a reader of the diff misses?

**State: collecting faults. No counted run has started, and there is no result yet.** Protocol: [`PROTOCOL.md`](PROTOCOL.md) (a draft until the commit "Fix the protocol of the gate").

## Next step

1. **The gate starts after 25 December, 03:00 UTC**, not before: on 23 December at 14:10 UTC about 35 usable faults were found, fewer than the 40 wanted.
   Until then only the search runs, without any model.
   Let the search finish. `regressions/` holds what it found; a script pushes it here about every 20 minutes. To go on after a loss of the
   machine: `setup/set_up.sh WORK`, copy `regressions/*.json` to `WORK/reg/`, then per line of `setup/jobs.txt`
   `python3 scripts/find_regressions.py WORK/clones WORK WORK/reg 2026-10-01 <project> <shard/shards>`. It skips the fixes already done. Then the same with
   `DEEPER_THAN=2026-01-06` for the projects whose clones reach further back.
2. `scripts/select_changes.py`, then `scripts/check_loud.py`. Read every case, complete `dropped.json` (key: reason; it holds the five decided on 23 December, out of the first 41 cases), then `scripts/draw_cases.py`.
3. Fix the protocol, commit, push. Only then the counted runs: `scripts/run_readers.py` with arms `plain,callers` on the first 20 faults,
   `scripts/grade_remarks.py`, `scripts/analyse.py ... 20`. The gate closes there if the better arm misses at most 2 of 20.
4. Otherwise the other faults, 20 harmless changes, the memory probe (`memory` arm), a second grading of 10 cases, the gate, the report.

Environment variables: `READER_MODEL` (mid-size), `GRADER_MODEL` (larger), `MODEL_LOG` (a private file that records which model answered).

| Folder | Holds |
|---|---|
| `regressions/` | per project, every fix looked at, the tests it repaired, and the change that broke them |
| `pilot/` | 3 faulty and 3 harmless changes read before the protocol, never counted |
| `prompts/`, `scripts/`, `setup/` | what is sent, what is run, and how the projects are installed |
