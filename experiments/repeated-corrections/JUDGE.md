# Independent judgement of the count of repeated corrections

**Verdict: the numbers hold; the recommendation is too strong.** The same *small rewrite* rarely comes back in a
later pull request. The count does not show that the same *rule* is rarely broken again, so it is no evidence
against general rules written by a language model.

*Correction*: one small expression replaced. *Kind S*: it changes a line the same pull request added. *Shape*:
the rewrite with holes for names and values. In brackets: the 95% interval, where the true value probably lies.

| Claim | What I found |
|---|---|
| Protocol pushed before the count | **Holds.** Pushed 03:13 UTC, first script 03:17, results 03:41, no forced push. Only *Deviations* was added later. |
| All deviations are told | **No**, four are missing (below). None turns a result around. |
| 89 of 1,468 corrections repeat, 6.1% | **Holds.** Run again: the three result files are the same to the byte. My own script, which compares words in changed lines and shares no code: 100 of 1,847, 5.4% (3.3 to 8.3%). |
| Number 1 is "refuted" | **"Missed, but uncertain" is right.** The interval holds 10%, and the protocol asks for "uncertain". |
| 2 of 30 shapes are right for a rule | **"Fewer than 10" holds.** Judged before opening the answers, knowing `AGENTS.md`, I say yes to 4: also the two `TextFile` shapes, as the report itself notes. With a condition on where to apply them, `dataclass` to `dataclass(frozen=True)` and `Exception` to `DataclassException` pass too: at most 6. |
| At most 89 corrections saved | **Only for this kind of correction.** It is also generous: by my reading about 27 of the 89 repeat for the same reason. The others only look alike. |

**Deviations not told**

1. The protocol promised number 1 with mass rewrites *kept*: 7.4% (3.1 to 11.4%). It is only in `counts.json`;
   the report gives 6.6%, the answer to another question.
2. The judges should have had different orders. `judge.sh` gave them orders that differ in 3 of 30 places.
3. The word "uncertain" for number 1.
4. Number 3 (is a shape already covered by a check) and the test of 200 corrections have no script or saved result.

**What the count cannot see**

- *Most corrected code.* In the last 100 pull requests, 4,226 code lines were replaced or removed by the pull
  request that had added them. Only 1,614 (38%) lie inside a counted correction.
- *The same rule with other words.* `'plan.yaml'` to `PlanDocument.MANIFEST` and `'mode'` to `ReportKey.MODE` are
  one rule, "name a fixed text", but two shapes. A rough search finds that rule in 45 pull requests (6 of the
  last 100), and "an own type instead of `str` or `int`" in 63 (18). The report's top shape is in 14.
- *Planted cases.* Of seven repeats a person would count, the strict shape found one whole. It missed, for example,
  `str(self.path)` after `str(path)`, and `check=True` added to a call with one more argument. It wrongly
  counted `4` to `5` in two unrelated places.

*How much it changes.* With nine such groups found by a script, number 1 is 8.5% (4.5 to 13.1%), still uncertain.
I also read 80 random changed places: 12 of 40 the count can see and about 4 of 40 it cannot are of a kind the
project's rules ask for and that comes back. That is about a fifth of all, or an eighth without one renaming
commit. So counted by rule, 10% may well be passed. Most of these need judgement (a better name, the right
type), so this does not show that a fixer would work.

**Recommendation.** Supported: *do not build fixers that replay one exact rewrite here*; number 2 makes that safe.
Take back "nor by a language model": it can write the general rule with its conditions, which was not measured.
Before spending on it, count once *by rule*: draw 100 corrections, let two people name the `AGENTS.md` rule behind
each, and see which rules return in later pull requests and can be checked by a script. Until then, keep
writing checkers by hand.

**Not checked.** Number 3 was not measured again. The 27, the groups and the 80 places are the reading of one
language model, not of a person. Files that are not Python, and corrections made before a first commit, were
not looked at.
