# Judge's report: experiments/second-look at bb8ca6fbb

> The report of a separate judge, itself a language model, on the first version of this folder. Copied words of reviewers' comments and the name of one commenting account are left out and marked with
> [left out]; nothing else is changed. The judge's own scripts are not kept here. What was corrected is under "After the judge" in `README.md`.

**Verdict.** The counts hold: I recounted the main tables from the raw data without finding one wrong number, and my blind reading of 24 comment grades agreed 24 of 24. Several sentences around the numbers go further than the data, and the public folder copies reviewers' comments although the README says it does not.

## Claims that fall or must be weakened
1. "The texts of the comments are not kept here." False: report.html quotes two review comments verbatim, with the pull requests named (superset 44091, deer-flow 5214). Decide whether to keep the quotes; either way the sentence is wrong. No other copied comment body found (70-character overlap search, which misses short copies). One address found, `author@example.com`.
2. "The long sentence is no better" / "Drop the long sentence." Not shown. S minus R is -1.3 points, range -9 to +5: S could be 5 points better, about 30% more than R's 17%. S was also cut off more often (7 vs 3 runs). On the 23 pull requests where neither was stopped it is 11 vs 12 of 64 (-11 to +6), so the cut-off does not hide an S gain I can see. Say "no better result seen; 2 to 4 times the time". The pre-set stop rule was applied as written.
3. "A difference of less than about 7 points would not show." 7 is the half-width of the range, not what the test can detect (roughly 10 or more). PROTOCOL.md had said about 12; the README changes it without saying so.
4. "Neither helped with exists-already/belongs-elsewhere" and "nothing on design". 15 of the 28 such points are in this repository, where both met nothing of any kind. In public projects it is S 1/13, R 0/13 (others: 10/38, 13/38); 0/13 is compatible with a true rate near 20%. B named 4 of 16. The README itself says the groups are unreliable. "Design" was never a group.
5. "The short one costs about 25 cents and 2 minutes ... a cheap habit." 2.3 is the median; the mean is 6.0 minutes and 3 of 30 runs hit 25 minutes. $0.25 is the mean of the 28 runs with a price, so it leaves out stopped runs.
6. "Took two to four times as long and wrote twice as much." Time: 4.1 by medians, 2.1 by means, median per-pull-request ratio 2.4 (5 of 30 at 1.0 or less). Added lines 1.8x, removed lines equal (847, 844), edits 1.7x.
7. "Tests that passed before and fail after: 0." Literally true, but the script sets aside tests that passed before and no longer exist: 9 under S, 19 under R (core-181228 R 10). All I listed were removed or renamed by the arm's own edits. Not reported anywhere.
8. "The four failing new tests of S." It is 4 pull requests with 11 failing new tests (basstler-442 has 8). "4 vs 0" holds: 7 of those 8 need a browser, like R's excused one, but the 8th fails for real (I ran it: `TypeError: str expected, not UserDirectoryVariable`). The 7 browser tests stay unverified.

## Claims that hold (checked with my own script, judge-second-look/recount.py)
- 12/78 and 13/78, ranges 7-27 and 8-28 (20,000 redraws, other seed: 7.0-26.9, 8.0-28.4); partly 15 and 14; per-pull-request 19% and 21%; luck 0/72; groups.
- Other edits 167 (138/25/4) and 97 (81/14/2), 17% and 16% with ranges; lines, minutes, stops, dollars, run and grading money; both 10, only S 2, only R 3, neither 63.
- Parts, all 30 rows of the per-pull-request table (met, named, tests passed before), B 15/35, B minus R +23 (+8 to +41).
- Stop rule: in the first PROTOCOL commit, before the first run commit (commit times only; push time not checked). Later changes: run limit, grader retry, test script, added rows. I see none that favours an arm; all 30 were run, so the limit change did not select cases.
- Seeing half the met-counts during grading: prompts and grader did not change after 15:21, so it cannot have moved grades. It could touch the second reading and the wording. Minor; keep it disclosed.

## My rates beside the published ones
| | published | mine |
|---|---|---|
| Comment grades, agreement (24 pairs, seed 987654, 12 met/12 not) | 20/20 | 24/24 (95% about 86-100%) |
| Other edits needless or wrong (24, seed 424242) | graders 17%; second reader "nearer 40%" | 8/24 = 33% (about 18-53%); graders on the same 24: 4/24 |
| Agreement on those edits | 14/20 | 15/24 |
| B "named" (all 15 read) | 15 | 14 yes, 1 partly; 2 of the 14 only as a closing remark |

- Comments: blind to each grade, but I had already read the README's per-pull-request counts. Three of my "met" (pennylane-10130) rest on changing code where the reviewer suggested changing the test; one (xagent-2125) is borderline.
- Edits: 6 the graders called useful I call needless; 2 the reverse; 1 "wrong" I call needless. I found no wrong edit, but read excerpts and ran none of them. The graders' leniency holds in direction; still under half.
- B partly: opentelemetry, [left out]: the finding gives another reason and offers the reviewer's fix only as an alternative.
- 20 other B findings (seed 31337, of 133): 13 worth acting on, 7 true but minor (style, wording, process), 0 seen to be false. Judged from the text, not reproduced, so "false" is weakly tested.
- So "list first, then repair" is worth testing: of B's 15, R met only 6. But "found twice as much as either repaired" compares naming with repairing, under two different grading questions, and B's long findings often carry several asks. It is no evidence that repair would improve.

## Is the set of comments fair?
- 12 read (seed 555): all ask for something and led to a change by the judge's account. 2 are bare back-references ([left out]) that mean nothing without their thread; 2 are questions, one answered by defending the behaviour; 2 are from [left out], by its name an AI account, which the bot filter missed although the README says "comments that people made". Without its 2 comments: S 11/76, R 12/76.
- Of all 78: 32 have thread replies. All 24 basstler comments are on the start commit; several are back-references ([left out]), which adds to that zero.
- 12 public comments were made on a later commit than the start. The line exists at the start, and the arms met some. One (mteb, [left out]) needs facts no run without network could have.
- "Already repaired at the start": only the line's presence is checked by the script; I saw no case, but could not check public code.

## Must be corrected
1. The sentence about comment texts, or remove the two quotes.
2. "No better" -> "not seen to be better"; 7 points -> what the protocol said or a computed figure.
3. Limit the "exists already" and "design" claims; say this repository supplies over half of that group and scored 0 on everything.
4. Cost line: mean 6 minutes, stopped runs unpriced. "Twice as much" -> added lines.
5. Report the removed tests; "four tests" -> four pull requests; mention the AI account.
6. report.html for a first reader: "likely range", "points met", "named", "other edits" (other than what?), "points" as percentage points are never explained; the two quotes are jargon ([left out]). It omits the luck check and the fixed rule that closed S. Its numbers match the README.

## Not checked
- Money for choosing, memory question and pilots ($4.61); the guessed $4; "74 of 75 runs read a rules file"; file counts; "no run cut off or repeated"; the memory test.
- Whether project tests give the same result on rerun (only basstler-442); any browser test; MySQL/Postgres behaviour.
- Grader noise: each run was graded once, so a 1-comment difference is inside unmeasured noise.
- The selection funnel, the 16 pilot and dropped cases, and whether commit messages shown to the agent hinted at review rounds (one B finding says pennylane-10099's message is "a list of review-round notes"; worth a look).
- Nothing was changed, committed, pushed or posted; no model run was started. My files are in this folder (p442/ and v442/ are a throwaway copy and environment).
