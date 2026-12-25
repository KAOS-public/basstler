# One sentence, on new programs

Does the sentence "each to someone who has seen none of the earlier ones and can see only this folder" in the instruction file keep programs right through 20 changes, on programs it was never tried on, and more than an equally long call for care? The question, the arms (A plain, N the sentence, P the call for care) and the rules are in `PROTOCOL.md`.

**Answer: not shown by the rule set beforehand, although every sign points the same way.** In five of the six new programs the runs with the sentence made fewer mistakes than both others; in the sixth (spans) all three were equal. The rule asked for six of six (p = 0.03); five with one tie gives p = 0.06.

Mistakes by cause after change 20, in round 1 and round 2 (36 runs, all complete):

| program | A plain | N sentence | P call for care |
|---|---|---|---|
| layout | 3, 4 | 0, 0 | 3, 2 |
| notes | 1, 1 | 0, 0 | 1, 1 |
| query | 3, 2 | 0, 0 | 2, 3 |
| shifts | 2, 2 | 0, 0 | 4, 2 |
| spans | 0, 1 | 0, 1 | 0, 1 |
| stock | 1, 1 | 0, 0 | 2, 1 |
| **sum** | **21** | **1** | **22** |
| sum with the first verdicts | 25 | 3 | 26 |

- **The sentence against plain (N, A)**: fewer in 5 programs, more in 0, equal in 1. p = 0.06, not shown.
- **The sentence against care (N, P)**: the same, p = 0.06, not shown.
- **Care against plain (P, A)**: fewer in 1, more in 2, equal in 3. No sign that asking for care helps, and those runs cost the most.
- With the first verdicts the counts of programs are the same. "First verdicts" are those before the rule that a message may stand on either output (`PROTOCOL.md`, "An error in the material"). All tables: `results/both-rounds.md`.
- A permutation test of the runs gives p < 0.001 for N against A and against P. It speaks only about these six programs, and the protocol gave it no claim.

What it cost, as the mean per run: 2.75 dollars for A, 3.08 for N, 3.55 for P. The programs have 581, 585 and 618 lines of code, so P's are 6% longer.

**What the sentence changes.** All twelve N runs wrote a file with the rules (README.md or REQUIREMENTS.md, about 3,400 words at the end) and kept it up to date. No A or P run did. Nobody had asked for it. 39 of the 44 mistakes are an older rule that was not applied to something newer. For the 43 mistakes of A and P, the missed rule stood in general words in the folder 6 times; 19 times it stood there only for the things that existed, 17 times in no words, and once it was in the requirement being worked on. In N's folder at the same moment it stood in general words in 42 of 43 cases (`results/rule-in-reach/`, not a blind count). The file is close to a copy of the requirements: the judge found 45 to 100% of their wording in it, about 75% on average. So the likely cause is that the specification stays in the folder. Whether the sentence is needed for that, or a plain "keep all requirements in a file" does the same, is open: no arm was told only that. It would be the next experiment.

## Weak points

- One model at one setting, and one way of working: every change goes to a fresh session that sees only the folder.
- Six programs. With one tie the rule could not be met any more, however large the difference.
- The mistakes repeat: the 43 mistakes of A and P are about 17 different ones, and the same error often comes back in both arms and both rounds. They are not 43 independent pieces of evidence.
- The requirements hold many rules "for everything, now and later", because the writer was asked for chains in which early rules matter later. 474 of the 860 hidden tests check an older rule on something newer. In work with fewer such rules, or where the old requirements can be looked up, the sentence has less to win.
- The requirements of shifts and notes do not say on which output messages go. The rule for this was written after round 1, before the blind count. Both tables are shown.
- P is not only a call for care: it also says that hidden tests check everything.
- The hidden tests do not find every mistake. The judge found one more in `notes` (`plan` with `--only`), in all four runs of A and P and in none of N. The counts are lower bounds and were not changed. With that mistake added they are 23, 1 and 24 instead of 21, 1 and 22, and the answer stays "not shown" (`results/added-cases/`).
- How the rounds are put together was written after round 1 was seen and before round 2.
- The count is blind to the arm, but in 5 of the 12 N programs the code names the file of rules. The writers, the readers, those who counted and the agent under test come from one family of models.
- Between the rounds the command-line tool went from 2.1.357 to 2.1.358. All arms of one round used the same version.
- In round 1 the agent that read the rules searched the tests by keyword; in round 2 it read them line by line.

## Not done

One run per arm with another model was allowed if money was left. The runs so far cost 115.03 of 130 dollars. Three runs with the larger model would cost about 15 to 16 at list price, more than the 14.97 left, so they were not started.

The protocol also names an automatic count of faults as in the experiment before. That script reads answers of another form and was not adapted; the share of failing tests (A 54, N 1, P 54 tests in all) stands in its place.

## The judge

A fresh session tried to prove this wrong and could not (`judge/REPORT.md`). Its 74 new tests on four programs failed 6 times for A, 1 time for N and 8 times for P; the one of N is its known mistake. `judge/ANSWER.md` says what was changed after it.

| folder | what |
|---|---|
| `projects/` | requirements and hidden tests |
| `reference/` | a program that meets them at each step |
| `writers/` | how these were written, by whom, and what was unclear |
| `arms/` | the three instruction files |
| `harness/` | runs, tests, blind count, tables |
| `results/round-<n>/<program>-<arm>-<n>/` | what the agent did (`talk.jsonl.xz`), the program with its history (`program.bundle`), the verdicts (`record/`) |
| `results/causes/` | the blind counts; `key.json` says which letter is which run |
| `results/both-rounds.md`, `results/rule-in-reach/` | all tables with the list of mistakes; where the missed rules stood |
| `judge/` | an attempt to prove this wrong, and the answer |
