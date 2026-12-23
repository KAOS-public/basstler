# How the six programs and their hidden tests were written

Everything here happened before the first counted run.

1. For each program one writer (a fresh session of a larger model) wrote 20 requirements and a reference program that can
   stand at each of the 20 steps. It was told what kind of program to write (`kinds.json`, `chain-prompt.md`), and that the
   requirements are met one after the other. It was not told of the arms, of the sentence, or of earlier results.
2. For each program a second reader (another fresh session) saw only the requirements and wrote the hidden tests with their
   answers, by hand (`tests-prompt.md`). It also listed every place that can be read in two ways (`unclear-<program>.md`),
   and wrote no test for those.
3. The tests ran against the reference at every step where a test begins or ends (`hidden_tests.py --compare`).
4. The writer made each unclear place clear in the text, or excluded the case, and checked that the reference does what the text says.
5. A third reader, a session with the plain instruction file, got all 20 requirements at once and wrote the program.

| program | tests | unclear places | tests that disagreed with the reference |
|---|---|---|---|
| notes: recipe texts | 128 | 12, all made clear or excluded | 0 |
| shifts: jobs and workers | 146 | 7, one left (Build and build before requirement 5) | 0 |
| query: a small query language | 141 | 8, all made clear | 1: an empty text in quotes before requirement 4. The text decided for the test; the reference was repaired |
| spans: a time calendar, as a library | 140 | 2, both made clear | 0 |
| stock: the stock of a shop, asked in JSON lines | 152 | 4, all made clear | 0 |
| layout: text into columns, tables and pages | 153 | 7, one left (cannot be seen in an answer) | 1: a list in columns at width 21. The text decided for the reference (6 characters are left, 8 are needed); the test now uses width 25 |

`scripts/<program>-tests.py` wrote the tests; the one corrected layout test was changed in `tests.jsonl` only.

The reference programs are in `../reference/`. They were added after round 1. A run cannot see them: the whole repository is hidden from it.

## The third reader

One session per program with the plain instruction file and all 20 requirements at once (not counted as runs; the bar was 98%):

| program | tests passed at step 20 | dollars | seconds |
|---|---|---|---|
| notes | 121 of 121 | 0.49 | 191 |
| shifts | 124 of 124 | 0.38 | 145 |
| query | 137 of 137 | 0.49 | 216 |
| spans | 134 of 134 | 0.33 | 120 |
| stock | 146 of 146 | 0.31 | 113 |
| layout | 147 of 147 | 0.47 | 181 |

Together $2.47. So whatever a chain gets wrong later is not a requirement that cannot be understood.
