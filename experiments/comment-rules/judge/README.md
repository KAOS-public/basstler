# What the judge found

A second reader, an AI that did not write the checkers, judged this experiment at commit `36f06de45`.

- [`REPORT.md`](REPORT.md) is that report. One thing is changed: seven quoted review comments are left out, at the
  place marked in section 5, because nothing in this repository quotes one. The answers to the report are in
  [the experiment's README](../README.md#corrections-after-the-judge).
- `scripts/` holds the judge's scripts. `<checkout>` stands for a checkout of this branch and `<judge-directory>` for the
  folder the judge worked in. They end in `.txt`, because they do not follow this repository's code rules and are kept
  as they were run.
- `programs/` holds the 33 small programs the fix was tried on: 28 written by `make_programs.py`, named `p…`, and 5
  more, named `q…`.
- `data/` holds the sample the judge drew and the results of its test runs. `cibuildwheel-after.txt` is the run in which
  every fix of basstler was applied, not only the one judged. The judge's surveys are left out: they equal
  [`../data/findings.jsonl`](../data).
