# Statement alarm: do statements warn about faults that a reader of the diff misses?

**State: the cases are drawn; there is no result yet.** Protocol: [`PROTOCOL.md`](PROTOCOL.md).

## Next step

The cases are drawn (`cases.json`, 40 faulty and 20 harmless) and the protocol is fixed. The counted runs, in order, with a WORK folder as `setup/set_up.sh` builds it:

1. `scripts/run_readers.py` with arms `plain,callers` on the 20 faults with `order` up to 20, `scripts/grade_remarks.py`, then `scripts/analyse.py ... 20`.
   The gate closes there if the better arm misses at most 2 of 20.
2. Otherwise the other 20 faults, the 20 harmless changes, the memory probe (`memory` arm), a second grading of 10 cases, the gate, the report.

A run that is done is kept, so every step can be started again.

Environment variables: `READER_MODEL` (mid-size), `GRADER_MODEL` (larger), `MODEL_LOG` (a private file that records which model answered).

| Folder | Holds |
|---|---|
| `regressions/` | per project, every fix looked at, the tests it repaired, and the change that broke them |
| `pilot/` | 3 faulty and 3 harmless changes read before the protocol, never counted |
| `prompts/`, `scripts/`, `setup/` | what is sent, what is run, and how the projects are installed |
