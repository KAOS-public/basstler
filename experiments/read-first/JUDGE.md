# Judgement of "Which changed functions should a reviewer read first?"

**Verdict: closing is right, but for another reason than the report gives.** The deciding half (10 pull requests) is too
small to decide much. All 103 pull requests together do decide: no simple order comes near 60%. The report's "no better
than chance" says too much: "most complex first" may be a little better. One flaw in the truth was missed.

*Chance*: reading in random order finds 30% of the mistakes in 30% of the changed lines. *Interval*: where the number lies in 95% of
10,000 new draws of whole pull requests. *Carried over*: the mistake stood in the code before; the pull request only rewrote its line.

| Claim | Finding |
|---|---|
| Protocol first, order frozen, deviations told | **Holds.** By GitHub's push times: protocol 05:58, answers 06:15, freeze 06:16:42, newer half 06:16:55. The run takes 3 seconds, so the times fit; a look before the push cannot be excluded. |
| Main numbers | **Hold.** My own script gives the same for every order (chance within 0.4 points). The facts about the functions and the cases, collected again, are the same. |
| Lines tied to the right pull request | **Holds as git sees it**, 15 of 15 by hand. But in 7 of the 15 the mistake was carried over. |
| Readers' answers | **Hold.** I judged 40 random cases before seeing the answers: 8 wrong, 32 wish, the same as both readers in all 40. |
| "Wrong when written", by that pull request | **Often not.** See below. |
| 279 functions are "enough to go on" | For the whole history. The deciding half has 21 functions from 10 pull requests, under both limits of the stop rule (40 and 25). The report does not say so. |

**What the report missed**

- **Carried-over mistakes.** #523 made arguments keyword-only in 2,141 functions. It counts for 40 of the 115 repaired functions of the
  newer half with the young ones, and all 40 mistakes stood there before. Without it "most complex first" falls there from 42.2% to
  35.4%. In the whole truth, a program that follows rewritten lines back finds 85 of 296 cases (29%) carried over; 59 to 121 with a
  stricter or looser match.
- **What the design could see.** With 10 pull requests an order must be about 30 points better than chance to be noticed in 8 of 10 tries. An
  order that truly reaches 60% would have met numbers 1 and 2 together in only 1 of 3 tries (simulated). With all 103, about 10 points are enough.
- **Few sources.** One change for Windows text encoding (#220) repaired 47 of the 279 functions; batches of fixes repaired 146. The truth
  shows what these searches looked for, not every kind of mistake.

**Best estimate**, all pull requests together, for the most promising simple order, "most complex first":

| | Found in 30% of the lines | Better than chance by |
|---|---|---|
| Truth as stored (103 pull requests, 278 functions) | 37.0% (30 to 44) | 7 points (0 to 14) |
| Mistakes followed back to who wrote them (92, 225) | 34.3% (28 to 41) | 5 points (1 worse to 11 better) |

About 3 of these points come from naming the winner afterwards, so 2 to 5 points are left. When the order is chosen without the pull request it is
tried on, the result is 26.5% (17 to 43) on the stored truth and 34.3% (15 to 41) on the corrected one: not clearly better than chance.

**Does it answer the purpose?** Only in part. A list "read these first" must name a few functions, and a reader must be able to see the
mistake there; neither was tested. The five most complex functions hold 56 of 266 repaired ones (21%) in 13% of the lines. No trace is
left by mistakes nobody repaired, by those found in review before the merge, or by repairs that only add lines (110 of the 1,072
functions that the repairing pull requests altered). Mistakes between functions are not seen as such.

**Conclusion.** Size, complexity, tests reached by name and earlier repairs do not say where to read first: the best of them finds about 34% of
the later repaired functions in 30% of the lines, and every interval on all pull requests ends below 50%.

**Recommendation.** Keep it closed; do not repeat it with more such facts. If one more measurement is made, the cheapest is to let a model that sees
only the pull request name the functions to read first, on these pull requests, with carried-over mistakes followed back and the
limit fixed before: at least 45%, interval above 30%. That is about 90 questions, and the truth is there already.

**Not checked:** the readers' prompts and the answers asked again; whether pull requests without a repair word also repaired something; each
carried-over case by hand (I read all 40 of #523 and 14 others; in a few of those the earlier line only looks alike).
