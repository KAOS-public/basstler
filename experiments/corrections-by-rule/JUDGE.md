# A second look at this experiment, by someone who did not build it

**Verdict: the counting is right, and no list of checkers follows from it. But it does not show that rules matter
little in review, because it mostly counts other work. *Frozen by default* is not worth a checker.**

A *self-correction* is a run of lines a pull request added and later replaced itself. A *reader* is a fresh run of a
language model. *Narrow* asks which rule the shown lines broke; *wide* also counts the rule behind the larger change.

| Claim | What I found |
|---|---|
| Protocol pushed before the draw, deviations told | Holds: pushed 03:59:52, draw 04:03:36, never forced. I found no untold deviation. |
| The draw can be repeated | Holds: 2,089, 1,690 and the same 200, byte for byte. |
| 24 of 200 (12%); wide 60 (30%); no rule in 5 pull requests | Holds with my own script: 7 to 18%, 21 to 40%, 0. The 200 come from 114 commits. |
| The readers can be trusted | Mostly. I named 60 before opening their answers. Narrow: a rule in 9, theirs 6 and 5, same answer in 57 and 55. Wide: 21, theirs 18 and 18, same answer in 51 and 51. My 15% and 35% change no result. |
| The units are sound | Mostly: in about 4 of my 60 the old lines stand beside unrelated new ones. |
| "Many rules are younger" | Too careful: 10 of 132 were missing before the first of the 100, 4 before the 50th. |
| Number 2 is "refuted" | Too strong: a rule behind one correction in each of 10 pull requests reaches 5 in only 21% of such draws, in each of 15 in 60%. |
| Frozen by default: 20 of 40 reports right | Too high as "add `frozen=True` here": 14 of the 20 can be frozen alone. `PullRequestRecord` is changed from another file; the other 5 have unfrozen relatives or I did not try them. |

## What the report missed

- **Corrections made for a review look different.** Where the commit message says it answers a review, a rule is behind
  16 of 21 (wide; 76%, 55 to 96%), elsewhere behind 44 of 179 (25%, 16 to 34%). Only 7 pull requests say so, and I made
  this split after seeing the data. The 16 name 10 rules, none in more than 2 pull requests: mostly names, types, design.
- **At most 4 for each pull request** hides just these: 300 of the 1,690 say they answer a review, 21 were drawn.
- **Later pull requests correct too:** the 100 took away 6,715 Python lines an earlier one of them had added (of any
  kind, normal growth included), against 4,907 in the self-corrections. None of it is counted.
- **Never visible here:** what was put right before a commit, what was only asked, mistakes that were merged. 35 of the
  100 have no self-correction. Rewritten history hides little: 4 of the 100 branches were force-pushed.

## Is *frozen by default* worth a pull request?

Main has 886 frozen dataclasses and 137 that are neither frozen nor exceptions. Of the 72 whose own file changes no
field, 46 (33 outside tests) can be frozen by that one word: the tests of nine packages ended as well as before. Three
kinds of class failed because another file changes them, which a checker reading one file cannot see.

All 33 are older than the rule. In the 94 pull requests merged since, 22 unfrozen classes came in; 3 of them, all in
tests, are among the 46. `code-rules check` reads only changed lines by default, so a checker would rightly have spoken
about 3 times. A maintainer gets one tidy-up of 33 lines, not shorter reviews. Do that once by hand, if at all.

## Recommendation

**Build no checker from this count: the rules people correct for are many, each is rare, and most need judgement. Which
review work a script could save stays open, since self-corrections are a poor stand-in for it.**

Cheapest next measurement, only if the question still matters: name the rule behind each review remark of the last 20
reviewed pull requests, and stop if no rule a script can check stands in 5 of them.

## Not checked

The 11 of 200 that existing checkers report; whether the two other prototypes were judged rightly (I only recounted);
review remarks; time saved. I am a language model too and may share the readers' mistakes, and I had read the report's
examples before naming my 60. 88 browser tests could not start here, before or after freezing; for two of the nine
packages I ran the tests only after freezing.
