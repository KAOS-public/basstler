# Judgement of "Can a language model say what to read first?"

**Verdict: the numbers are right, but "all three met" holds only for this mixture of mistakes. For the 38 mistakes that somebody is
known to have met in use, number 2 is not met:** the model is better than chance there, but not shown to be better than the simple
order "most complex first". A trial in front of real reviews is reasonable. Leaving functions unread is not.

*Number 1*: share of the later repaired functions that stand in the first 30% of the changed lines (chance finds 30%). *Number 2*: that,
minus the same for "most complex first". *Number 3*: share of the model's sentences about repaired functions that name the mistake.
*In brackets*: where the number lies in 95% of new draws of whole pull requests. *Truth*: the list of mistakes that were repaired later.

| Claim | Finding |
|---|---|
| Protocol first, deviations told | **Holds, two small gaps.** GitHub's push times: truth 06:52, protocol 06:56, answers 07:20, results 07:27. Not told: the scoring script changed after the protocol (harmless, my own agrees). Prompts, control and answers came in one push, so their order cannot be seen. |
| Nothing of the repairs reached the model | **Holds.** I read 16 prompts in full and searched all 88. |
| 50.2%, 16.6 points, 33.2% | **Hold.** Own script: 50.2% (44 to 57), 16.6 (8 to 26), 33.2% (27 to 40). |
| The truth blames the right pull request | **Mostly.** Of 20 functions followed back by hand 16 are right, 3 wrong (the mistake is older) and 1 is half right. "53 of 54" is too good; "15 of 19" fits. |
| Readers say fairly whether a sentence names the mistake | **Holds.** I judged 40 before seeing their answers: the same in 39. A sentence taken from another function of the same pull request "matches" in only 4% (16 of 376), so the sentences are not just vague. |
| The model may know the repairs from training | **No sign of it.** Asked without tools, it knew neither the project nor any of 6 repairs. On functions written before November it is no better (49%) than on those of December (58%). |

**Who found the mistakes?** Sorted by what the repairs' public descriptions and the issues they name say, before I saw the numbers per group:

| Found by | Functions | Number 1 | Number 2 | Number 3 |
|---|---|---|---|---|
| Somebody who met it in use | 38 | 49% (34 to 67) | **5 points (15 worse to 25 better)** | 33% (19 to 49) |
| A failing check or a fixed rule (36 are Windows text encoding, #220) | 39 | 32% (22 to 45) | 2 points (16 worse to 19 better) | 14% (5 to 26) |
| Not stated, repaired in a batch of fixes | 94 | 58% (49 to 66) | 26 points (13 to 39) | 43% (34 to 53) |
| A stated search of the code (3), or not stated and no batch (17) | 20 | too few | too few | too few |

- *Told, not measured:* whoever landed the batches says that most of their mistakes were found by models reading the code, a smaller part by
  users and a person's review. The public texts neither prove nor contradict it. The model does best on exactly this group.
- With 38 mistakes only a lead of about 28 points would be noticed in 8 of 10 tries. So number 2 is open there, not refuted, and
  the gap to the batches is not proven either (4 points smaller to 44 larger).

**What a reviewer pays.** The middle pull request has about 25 changed functions and brings 9 sentences, of which about 5 are wrong. (A fresh
reader agreed on 58 of the report's 60; of 36 sentences from the first five places I call 16 right.) It has one later repaired function. The first five functions hold 42% of all repaired ones, but only 19% together with a sentence that names the
mistake. Who stops after 30% of the lines misses half of the repaired functions.

**What the report missed**

- Only pull requests with a known mistake were asked: 93 of 282. The others cost the reviewer sentences too, so the gain for each pull
  request is about three times smaller than it looks.
- An older simple order, "new functions first, then most complex", finds 37%, more than the 34% of the one compared with. The model still leads
  by 13 points (4 to 22) on all mistakes, but by 0 on those met in use (22 worse to 22 better).

**Conclusion.** The model's order is better than chance, also for mistakes met in use, and its sentences are specific. That it beats a simple
order is shown only for the mixture, which leans on mistakes that were probably found by models.

**Recommendation.** No further measurement on this truth: an 8-point lead would need roughly 460 mistakes met in use. Cheapest next step: show
the first five functions with their sentences in real reviews, count which the reviewer accepts, and let every repair state how its mistake was found.

**Not checked:** the list "Still wrong on main"; whether each question was asked only once; whether answers were seen before the protocol was pushed;
the other 171 functions of the truth by hand. The groups are my reading of the texts, compared with one reading by a model. No reviewer took part.
