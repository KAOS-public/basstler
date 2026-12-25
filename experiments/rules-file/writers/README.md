# How the four trial programs and their hidden tests were written

Everything here happened before the first of the five runs. It repeats what `../../one-sentence/writers` did, with the changes of the plan.

1. One writer per program (a fresh session of a larger model) wrote 24 requirements and a reference program (`kinds.json`, `rules.json`, `chain-prompt.md`). It was not told of the ways compared or of earlier results. Six requirements in each chain withdraw, change or limit an older rule.
2. A second reader (another fresh session) saw only the requirements and wrote the hidden tests by hand (`tests-prompt.md`). It listed every place with two readings (`unclear-<program>.md`) and wrote no test for those.
3. The writer made each such place clear or excluded the case. No place is left.
4. The tests ran against the reference at the first and last step of each.
5. One session per program got all 24 requirements at once, with the plain instruction file. It is paid from the 30 dollars.

| program | tests | that hold at the end | of these, older rule on something newer | unclear places | tests that disagreed with the reference | all at once: passed | dollars |
|---|---|---|---|---|---|---|---|
| trial-many-1: members and fees of a club | 181 | 168 | 36 (21%) | 7 | 3, see below | 168 | 0.27 |
| trial-many-2: bookings of a guest house | 162 | 138 | 45 (33%) | 4 | 0 | 138 | 0.30 |
| trial-few-1: pay slips, a library | 155 | 138 | 10 (7%) | 5 | 0 | 138 | 0.32 |
| trial-few-2: referee of a board game | 191 | 174 | 4 (2%) | 4 | 0 | 174 | 0.32 |

The three tests say that a word is no statement before the requirement that adds it. The reference need not refuse such words, so the tests are right. They end before the last step and do not touch the result.
