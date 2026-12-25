# Which written rule was behind a pull request's corrections of its own code, and does it come back?

**Mostly none, and hardly any rule comes back often enough to show in this sample. All three limits are missed, so this
count gives no list of checkers to write next.** One rule, *dataclasses are frozen by default*, is a candidate, on
thin evidence. If a correction also counts when it only follows from another change that a rule asked for, the first
number passes its limit (30%, uncertain); the second still fails.

## How it was counted

A *self-correction* is a run of neighbouring Python lines that a pull request added in one commit and replaced or
removed in a later one. In the last 100 merged pull requests that change Python there are 2,089, in 65 of them.
Three *mass commits*, which make one same change in more than 20 places (25, 22 and 100), hold 399 and are left out.
200 were drawn from the other 1,690, at most 4 from one pull request; they come from 61.
Two *readers* (fresh runs of one language model, in different orders, not told the question) saw old code, new code and
commit message, and named one of the 132 rules of `AGENTS.md` or "none". Only equal answers count. `PROTOCOL.md` was
pushed before the draw.

## The three numbers

| | Limit | Found | 95% interval | |
|---|---|---|---|---|
| 1. Self-corrections a rule asks for | 25% | 24 of 200, 12% | 7 to 18% | **refuted** |
| 2. Rules without a checker behind some in 5 or more pull requests | 3 | 0 (the most: 3 pull requests) | 0 to 2 | **refuted** |
| 3. Of those rules, decided by a short script | 3 | 0, as number 2 gives none | - | **missed** |

The intervals redraw whole pull requests.

- **Disagreements counted the other way** (one reader naming a rule is enough): number 1 is 34 of 200, 17% (11 to 24%);
  number 2 stays 0 (0 to 3). The readers gave the same answer 190 times: 166 "none" and 24 a rule.
- **A wider question**, added after seeing the result: which rule is behind the change *or behind the wider change it
  follows from*? Number 1 becomes 60 of 200, 30% (21 to 40%): **uncertain**. Number 2
  stays 0 (0 to 4). When one reader is enough, they are 38% (28 to 48%) and 1 (0 to 5). So number 1 depends on how
  "behind" is read. Number 2 stays below 3 in every reading, but in all except the first its interval holds 3.
- **What the others are:** both readers say 72 (36%) only follow from another change with no rule behind the block, and
  79 (40%) change what the program does.
- **Checkers that exist** (`code-rules check`, ruff, `krrood check`) report something on 11 of the 200 (5.5%). Of the 24
  with a rule behind them they report 3, but only 1 for that rule: a path turned into text with `str()` (#671).

## The rules that came back

| Rule | Pull requests (wider question) | One example | Prototype finds | Its reports are right |
|---|---|---|---|---|
| Never duplicate code | 3 (4) | #552: a `subprocess.run(...)` written out in a test becomes `SetupCheckRuns.in_directory(...)` | 0 of 3 | 5 of 11; on all of main 23 of 40 |
| Hard to misuse interfaces | 2 (2) | #548: `with_lease: bool` and `replaced_commit` become one `lease: PushLease` | not tried, needs judgement | - |
| Shared fields in one mixin | 2 (2) | #418: the field `difficulty` is taken out of the plan's item, which inherits it | 0 of 2 | 2 of 3; 26 of 40 |
| Frozen by default | 2 (1) | #506: `@dataclass` becomes `@dataclass(frozen=True)` on `RepositoryAnswers` | 2 of 2 | 3 of 3; 20 of 40 |
| Most specific type | 2 (2) | #407: `annotation_level: str` becomes `AnnotationLevel` | not tried, needs all uses | - |

Ten more rules stand in one pull request each. With the wider question six others come back: object-oriented design and
own types instead of `str` (3 pull requests each), never reimplement, simple names, unambiguous names and fixed texts as
enums (2 each). All rules and their corrections are in `results/counts_reader.json` and `results/counts_wide.json`.

**Frozen by default.** Among all 1,690, a dataclass is frozen in 11 places of 4 pull requests: #418, which wrote the
rule, and later #442, #485 and #506. The prototype meets both limits, but on 2 corrections and 3 reports (intervals 34
to 100% and 44 to 100%). On all of main it reports 143 places and half of the 40 read are right (35 to 65%); 15 of the
20 wrong ones are exceptions, which cannot simply be frozen and which it did not recognise.

## Can it be trusted?

- **Planted items:** both readers got all 10 right, 5 with a rule and 5 without. They were easy.
- **Orders:** 1 of 210 items stood in the same place for both, and 2 pairs of neighbours were shared.
- **Own code or not:** in 187 of 200 the longest old line stood nowhere in main's Python before the merge.
- **Prototypes:** each reports the broken example and nothing in the clean one. None of the 120 places they did not
  report was judged a break on main, nor were the 17 in the fixed test.

## Not checked

- Two runs of one model agree easily and may be wrong together; no person read the 200.
- 200 of 1,690 is thin: about 3 for each pull request. A rule behind few corrections in each of many pull requests can be
  missed. Number 2 says "not in this sample", not "never".
- Many rules are younger than some of these pull requests; that was looked up for one rule only.
- Corrections that only add lines, or only add or remove brackets, comments, docstrings or imports; mistakes nobody
  corrected; what reviewers wrote; how much review time a checker saves.
- The scripts are longer than allowed (deviation 8). All ten deviations are in `PROTOCOL.md`.

## Recommendation

1. Do not write a series of checkers on the strength of this count. Three of four self-corrections (76%) are, for both
   readers, new behaviour or a consequence of another change, and the rules behind the rest mostly need judgement.
2. If one is written, make it *frozen by default*, as one small pull request, with two conditions: leave out every
   exception, also one whose base is in another file, and show at least 80% right reports on main again. Expect little use:
   three later pull requests in this history. No automatic fix is supported by what was measured.
3. The two other prototypes should not be built as they are: they found none of their rule's corrections.

How to run it all again stands at the end of `PROTOCOL.md`.
