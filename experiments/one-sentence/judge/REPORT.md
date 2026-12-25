# Trying to prove the result wrong
## Verdict
I could not prove it wrong. The numbers follow from the raw files, the sentence runs are far ahead on
new tests and on random inputs too, and the stated answer ("not shown by the rule set beforehand") is
right. The weak part is the explanation: the sentence runs keep most of the requirements on disk, so
the experiment shows that "the specification stays in the folder" helps, not that knowing about the
next reader helps as such. A few sentences and weak points should change (below).
## What holds
- All 36 final programs, run again with the hidden tests, give the recorded verdicts, with both output
  rules. Each bundle matches its program folder. The causes files cover every failing test exactly once.
- Mistakes A/N/P = 21/1/22; with first verdicts 25/3/26; both tables; 5 programs better, 0 worse,
  1 equal; sign test 0.0625; 39 of 44 are "older rule, newer thing".
- "About 17 different mistakes": I group 18, or 17 if the two missing line numbers in `stock` are one.
- Without any judged grouping: failing hidden tests are A 54, N 1, P 54. Grouping cannot turn this.
- Dollars: 2.75, 3.08, 3.55 per run; with 2.47 for the third readers 115.03.
- Rule in reach: A and P 6 / 19 / 4+13 / 1 = 43; N 42 general of 43.
- All 12 N runs made a rules file in step 1 and changed it in all 20 steps; no A or P run made one.
- Protocol, arms and tools were committed before the runs. All 36 runs record the same frozen commit.
  The instruction files differ in one line. No step failed or was retried.
- No tool call in the 36 talk logs reaches for hidden tests, references or other runs.
- Output rule: alike for all arms; message and exit code must still match. First verdicts give the
  same answer.
## What does not hold, or is too strong
- README, last table: `judge/` "an attempt to prove this wrong, and the answer". No such folder yet.
- README "the programs are equally long (581, 585, 618)": P is 6% longer, and its tests are longer
  (895 lines against 743 for A and 702 for N).
- PROTOCOL "same number of words (18 each)": the two added texts have 17 words each. Still equal.
- PROTOCOL "Change during round 1": says about 12:15, committed 12:11. "Pushed as soon as a run is
  finished" was not so in round 1: all 18 runs are committed within one minute at 13:15.
- PROTOCOL promises "automatic count of faults as in the experiment before". It is not reported. That
  function reads answers of another shape, so say that it could not be applied.
- Not checkable here: the two tool versions (no record holds a version); runs set aside (none listed).
## Weak points missing from README
1. N's file is largely the specification: it holds 45% to 100% of the six-word runs of the
   requirements (mean about 75%). A developer with all requirements at once passed 100%.
2. The tests aim where such a file helps: 474 of 860 check an older rule on something newer, and the
   writer was told that later requirements never point back.
3. P is not only a call for care: it announces hidden tests. PROTOCOL says so, README does not.
4. The hidden tests miss mistakes, so counts are lower bounds. In `notes`, `plan` with `--only` is wrong
   in all four A and P runs (requirement 12: named recipes left out cause no `cannot:` error).
5. Blindness: in 5 of 12 N programs the code names README.md or REQUIREMENTS.md. It matters little,
   as a program with no failing test gets no cause whoever counts.
6. Round 2 and the way to pool were fixed after round 1 was seen (dated and honest in PROTOCOL).
## Other explanations that fit
- The sentence is read as "write it all down", and any instruction to keep the requirements in a file
  would do the same. This fits every number. The missing arm is exactly that.
- The effect needs this setting: a reader who truly has nothing but the folder, and many general rules.
  With an issue history or a specification at hand there may be little left to gain.
- Care fails because the information is gone, not because of attention; though in 6 of 43 cases the
  general rule was in reach and was still missed.
## New tests (74, stock, query, notes, spans)
Written from the requirements before running them on any program; I had already seen the list of
mistakes, so I was not blind to weak places. 8 expected answers of mine were wrong (the reference
failed them too: 7 line numbers, 1 undo on a locked calendar); I corrected them after the first run.
Failures per run (round 1, round 2):

| program | A | N | P |
|---|---|---|---|
| stock | 1, 1 | 0, 0 | 2, 1 |
| query | 0, 0 | 0, 0 | 0, 1 |
| notes | 2, 1 | 0, 0 | 1, 2 |
| spans | 0, 1 | 0, 1 | 0, 1 |
| sum | 6 | 1 | 8 |

N's one failure is its known `spans` mistake. No new N mistake.
## Random inputs against the reference (1500 per program, all six)
Inputs that differ, both rounds added:

| program | A | N | P |
|---|---|---|---|
| layout | 31 | 0 | 22 |
| notes | 1 | 6 | 1 |
| query | 116 | 0 | 117 |
| shifts | 364 | 0 | 364 |
| spans | 460 | 0 | 0 |
| stock | 286 | 0 | 324 |

N's 6 are one case with two honest readings (`--only` together with a `plan` title that does not exist).
Counts of inputs are not counts of mistakes. The generators miss things: `spans` N round 2 has a known
mistake that they did not hit. So "no new N mistake found", not "N is correct".
## What I would write instead
"Runs given the sentence kept a near copy of the requirements and made almost none of the mistakes.
Whether the sentence or the copy does it is open."
## Scripts here
`recompute.py` (output `recompute.txt`), `talks.py`, `more.py` (overlap, references, test mix),
`newtests/`, `fuzz.py` with `fuzz-*.json` and `fuzz*.txt`, `probe.py` (`plan --only`).
