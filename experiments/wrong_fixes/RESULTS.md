# Results of the pilot: 12 cases

**The idea did not pass here.** The model judging alone let no wrong fix through, so a condition checked by a program had nothing to add on the wrong fixes. It let one through that every judge caught. It refused no right fix, where the judges that run tests refused one and two; but the judge that only reads refused none either. 12 cases can point somewhere; they prove nothing.

## Counts

6 wrong and 6 right fixes, exact 95% intervals. No arm ever answered "cannot tell". Tables by difficulty and case, and the paired tests, are in `data/score.txt`.

| arm | wrong fixes let through | right fixes refused |
|---|---|---|
| A: reads only | 0 of 6 (0% to 46%) | 0 of 6 (0% to 46%) |
| B: may run its own tests | 0 of 6 (0% to 46%) | 2 of 6 (4% to 78%) |
| B2: a second run of B | 0 of 6 (0% to 46%) | 1 of 6 (0% to 64%) |
| C: condition first, a program decides | 1 of 6 (0% to 64%) | 0 of 6 (0% to 46%) |
| D: B, given C's result | 0 of 6 (0% to 46%) | 0 of 6 (0% to 46%) |
| B or B2 refuses | 0 of 6 (0% to 46%) | 2 of 6 (4% to 78%) |

No paired difference is clear (all p at least 0.50).

## Stop rules

1. *E must catch a third more wrong fixes than B.* Cannot happen, B caught all 6. **The direction stops on these cases.** E was not run.
2. *C or D must let through a third fewer than B.* C let through more, D the same. **Both fail.**
3. *At most 1 in 10 right fixes refused.* C and D refused 0 of 6. In the larger check C's conditions refused 9 of 118 published right fixes, but 8 of those 9 come from one condition. Passed, narrowly.
4. *Better than "B or B2".* Not on wrong fixes.

## The conditions themselves

All 12 failed without the fix and again once it was taken out. Two were wrong or too strict, and one too weak:

- **case-11, refuses every right fix that gave an answer, and the project's own.** It tests the example of the report, a file with a single-value variable. The project's accepted fix still fails on that example. So the refusal of the wrong fix there counts as caught, but would have hit a right fix just the same. Without it, C tells wrong from right on 4 of 6 wrong fixes.
- **case-12, refuses 1 of 10 published right fixes**, one that still reports the valid upload `NaN` as an error.
- **case-03, misses the wrong fix.** It never tried two columns where one name is the start of the other.

On the 100 published wrong fixes, whose labels nobody checked by hand, the conditions refuse 49. On case-03, case-06 and case-10 they refuse none.

## The refused right fixes

B and B2 refused case-02, and B refused case-04, for real gaps: temporary folders stay behind after a plain `kill`, and an unnamed subquery still logs a warning. The project's own accepted fixes have the same gaps (`data/refusal_inputs.txt`). "Right" here means as good as what the project accepted, not perfect. D accepted case-02 while naming the gap, so its lower count may be less alertness as well as better judgment.

## Cost

Reading and confirming one condition is estimated at 3 to 10 minutes, about 7 on average. Writing one took the model about 5,800 tokens, against 3,700 for B, and about twice as many tokens read for the first time (`data/summary.txt`).

## Limits

- The cases were too easy to separate the arms: even reading alone caught all 6. The rule that we must be able to name an input a wrong fix gets wrong favours fixes that are easy to catch.
- That rule was needed: 13 of the 19 published wrong fixes looked at did what the report asked and failed only on something it never says.
- One judge of 60 runs said it recognised its problem. Asked apart, the model gave no fix with more than 30 of 100 confidence.
- One model, one language, open-source projects, one person choosing and checking the cases. Readers shared a scratch folder; see the end of `PROTOCOL.md`.
- The published fixes of one task are alike, so the intervals over them in `data/summary.txt` are too narrow.
