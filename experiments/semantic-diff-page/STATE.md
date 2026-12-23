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

After the freeze (the first numbers stay the result):

- The independent edits: the frozen tool called harmful edits the same, all of them two
  imports that swap places. Two holes: two imports of one name, and an effect hidden
  because the package's own file already leads to the importing file. Both are repaired and
  each has a planted case.
- The judge's moved functions: the frozen tool calls none of the 8 the same
  (`results/judged-moves.txt`). Only the reason given for them became more precise.
- The held-out pull requests are measured with the frozen tool, from a clone at `f1eee3a48`.
- Everything is measured and `REPORT.md` is written. Nothing is left to do.

Where each number comes from (run from the repository's root with
`PYTHONPATH=test_support`; the frozen tool is `db1b980bb`, and `f1eee3a48` is the same tool
with the scripts):

| number | script | result, in `results/` |
|---|---|---|
| lines, seconds, same bytes | `measure.py 521 522 ... --output held-out.json --excluded 523` | `held-out.json`, `held-out.md`, `development.json`, `development.md` |
| the four that landed in a batch | `basstler semantic-diff <base> <head>` | `held-out-landed-in-a-batch.txt` |
| #523 and the slowest again | the command, timed | `timings.txt` |
| the same with the repaired tool | the command | `held-out-after-repair.txt` |
| why lines are left | `why_left.py`, on the repaired tool's documents | `held-out-reasons.txt` |
| my planted changes | `measure_planted.py` | `first-planted-run.txt`, `second-planted-run.txt`, `planted-variants.txt`, `planted-variants-after-repair.txt` |
| the independent edits | `measure_independent.py` | `independent-edits.txt`, `independent-edits-after-repair.txt` |
| the judge's moved functions | `measure_planted.py` | `judged-moves.txt` |
| random edits | `measure_mutants.py` | `mutants.txt` |

Numbers not in the report:

- My planted changes: the first runs missed 18 of 123 and 3 of 55; the repaired tool misses
  none of 189 (17 kinds) and proves 21 of 21 harmless ones, 15 of 21 when the project does
  not say where its imports start.
- Random edits of basstler's own functions, with the repaired tool: 0 of 3,543 called the
  same. They were not run to show that each changes behaviour.
- The development sample, with the frozen tool: medians of 0.4% (source) and 0.5% (tests).
- The held-out pull requests with the repaired tool: the same lines, but one more in #554.
- #523 by variant, source and tests: git 16,290 and 23,128; A 14,164 and 20,713; B 18,345
  and 22,811; C as git.
