# State

Done:

- The protocol, before anything was built.
- `packages/semantic-diff`, on `packages/code-catalogue`: the units of the two commits
  are matched, each is proven the same or left to read, and only the lines that differ
  are kept.
- 123 planted changes of 12 kinds and 20 harmless ones
  (`test_support/basstler_testing/dataset/semantic-diff`). The first run called 18 of
  the 123 the same (`results/first-planted-run.txt`); those holes are closed and the
  corpus now runs with none, both when the project says where its imports start and
  when it does not.
- The page, the JSON document, the command and their tests.
- `variants.py`: variants A (the triage's provers) and C (compiled code), and
  `measure.py`, which measures all three on merged pull requests.

Next:

- Freeze the variant after the development sample.
- Once frozen: fresh planted changes run once, the independent set of
  `experiment/harmless-edits` run once, the held-out pull requests, the report.
