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
- A second set of 55 planted changes, written before the freeze: its first run called 3
  of them the same (`results/second-planted-run.txt`); repaired.
- **Frozen at this commit: variant B**, the normal form with proofs for imports and moves.
  On the development sample no variant takes out many lines; B is the only one that calls
  none of the 178 planted changes the same (`results/planted-variants.txt`).

Next, all with the frozen tool:

- The independent set of `experiment/harmless-edits`, once.
- The held-out pull requests, once.
- Random mutants of real functions; the report; the page to publish.

After the freeze (the first numbers stay the result):

- The independent edits: the frozen tool called harmful edits the same, all of them two
  imports that swap places. Two holes: two imports of one name, and an effect hidden
  because the package's own file already leads to the importing file. Both are repaired and
  each has a planted case.
- The judge's moved functions: the frozen tool calls none of the 8 the same
  (`results/judged-moves.txt`). Only the reason given for them became more precise.
- The held-out pull requests are measured with the frozen tool, from a clone at `f1eee3a48`.
