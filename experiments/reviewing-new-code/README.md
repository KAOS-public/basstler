# What would help a reviewer judge new code faster, without missing more?

**Answer.** No new tool for the reviewer, as far as this data goes. The best next step is a small test of a **second look by the
author** (here: the writing agent) *before* the reviewer is asked: reread every new function, run the examples, break the new lines once. Of what
reviewers say about new code, about two thirds could be seen in the diff alone, and 72% changes the code. Whether this makes a reviewer *faster* cannot be read from
comments. Nobody was timed here.

- [PROTOCOL.md](PROTOCOL.md): the categories and rules, pushed before any comment was read, and what changed afterwards.
- [EXAMPLES.md](EXAMPLES.md): the three ideas played by hand on two real pull requests.
- [report.html](report.html): the same on one page, with a chart.
- `data/`: links to the 232 comments, every judgement, all numbers (`results.json`). No comment texts and no names.
- `scripts/`: the draw, the count, and the questions put to the archive.

**Corrected after an independent judge (another model run).** All counts were recomputed and hold. Agreement on 60 comments (kappa):
subject 0.79, what happened 0.56, who could have raised it 0.46, one sentence 0.70. So "who" is a rough figure, and "could be seen"
does not mean "would be found". Fixed rules checked by a program could raise 29 of the 192 comments, 26 of which changed the code;
the first version did not say this. The trial at Meta showed fixes *after* a reviewer's comment, so it is no evidence for a look before review.

## 1. What reviewers say about new code

192 comments from eight public Python projects (October 2024 to May 2025), drawn at random, each on a function or class that is new in a merged
pull request. 40 more from this repository are counted apart. A language model judged all of them; no person did. Each of the
eight projects weighs the same. In brackets: the 95% interval.

| Subject | Eight projects | of these, led to a change | This repository (40) |
|---|---|---|---|
| Names, comments, documentation, messages | 24.5% (18.5 to 30.8) | 42 of 48 | 11 |
| Tests | 16.2% (11.5 to 21.3) | 20 of 31 | 2 |
| Not needed, or simpler | 11.5% (7.3 to 15.8) | 16 of 22 | 2 |
| Wrong behaviour, missed case | 11.2% (7.2 to 15.7) | 18 of 22 | 1 |
| Style and type hints | 10.7% (6.6 to 15.3) | 18 of 21 | 5 |
| A question, to understand | 10.4% (6.5 to 14.7) | 4 of 19 | 3 |
| Exists already | 6.7% (3.1 to 11.0) | 11 of 13 | 4 |
| Belongs elsewhere, other shape | 5.0% (2.1 to 7.9) | 7 of 9 | 8 |
| Not what was asked for | 2.2% (0.5 to 4.8) | 2 of 4 | 3 |
| Other | 1.5% (0.0 to 3.3) | 0 of 3 | 1 |

**Changed the code:** 71.8% (65.3 to 77.8); this repository 29 of 40. In a further 7% it was not clear.

**Who could have raised it, at the least?** "Could" means that the facts are there. It does not mean that a program or model *would* find it. So these are upper limits.

| At the least | Eight projects | This repository (40) |
|---|---|---|
| A program with a fixed rule | 15.0% (10.2 to 20.4) | 10 |
| A language model that sees only the diff | 51.4% (44.2 to 58.2) | 6 |
| A language model that can read the whole project | 24.6% (18.7 to 30.7) | 18 |
| Only somebody who knows the aim | 9.0% (5.1 to 13.5) | 6 |

**Would one sentence by the author have answered it?** 15.2% (10.6 to 20.1); this repository 8 of 40. 19 of the 28 are questions, and 5 of the 28 changed the code.

**Can the judgement be repeated?** 60 comments were judged twice by the same model. Equal answers (and kappa, the agreement beyond chance, where 1 is
perfect): subject 93% (0.92), who 85% (0.78), what happened 87% (0.77), one sentence 93% (0.74). This is likely too good: part of
the second round came right after the first.

**What surprised.** Only 4 of 192 comments ask whether this was the right thing to build. That does not show that aims are fine. Such talk may happen
elsewhere (in the issue, in the general conversation), or a wrong aim is not noticed. Line comments cannot tell.

## 2. What studies say

I read parts of most papers and none from start to end. "Abstract" means no more than that.

| Study | People and data | Result | Read |
|---|---|---|---|
| [Tufano and others 2024](https://arxiv.org/abs/2411.11401) | 29 professionals, 72 reviews | Given a model's review first, they found as many planted problems (median 50%) and were not faster. They looked mostly where the model pointed. The authors advise to show it only after one's own review | results and limits |
| [Meta 2025](https://arxiv.org/abs/2507.13499) | randomized trials at work | Fixes written by a model, shown to reviewers: reviews took over 5% longer. Shown to the author only: no slowdown | abstract |
| [RevMate 2024](https://arxiv.org/abs/2411.07091) | Mozilla and Ubisoft | 8.1% and 7.2% of the model's comments accepted; 43 seconds more for each patch (median) | parts |
| [Crupi and others 2026](https://arxiv.org/abs/2602.11925) | 240 pull requests | The model raised 10% of what people raised (23% with near hits); about 40% of its further comments made sense | parts |
| [Human and AI review 2026](https://arxiv.org/abs/2603.15911) | 278,790 conversations | Suggestions by models are taken up less often than those by people; over half of those not taken up were wrong or solved otherwise | abstract |
| [Fregnan and others 2022](https://arxiv.org/abs/2208.04259) | 106 developers | One of two mistakes was found far less often when its file came last (18 of 50 against 34 of 56) | parts |
| [Rahman and others 2026](https://arxiv.org/abs/2609.22610) | 330,343 pull requests | Each further file lowers the odds of a comment by 8.7%. No experiment | first quarter |
| [Tests first, 2019](https://doi.org/10.1109/icse.2019.00110) | 93 developers | Same share of mistakes found in the code, more in the tests, fewer remarks on upkeep | abstract |
| [Checklists, 2022](https://doi.org/10.1007/s10664-022-10123-8) | mostly beginners in review | No strong link between guidance and result | abstract |
| [Smaller changes, 2019](https://arxiv.org/abs/1805.10978) | experiment | Fewer false alarms, no more mistakes found | parts |
| [Descriptions, 2026](https://arxiv.org/abs/2602.14611) | 80,000 pull requests | Saying what feedback is wanted goes with 64 to 72% higher odds of a merge. No experiment | parts |
| [Summaries by a model, 2024](https://arxiv.org/abs/2402.08967) | 18,256 pull requests | Go with less review time. No experiment, so the cause is open | abstract |
| [Agents and understanding, 2026](https://arxiv.org/abs/2607.26375) | 54 students | Agents help to finish, and harm understanding | abstract |
| [Code labelled as a model's, 2026](https://arxiv.org/abs/2606.26505) | eye tracking | Same care, more time | abstract |

**What I take from it.** Help that is put in front of the reviewer rarely saves time, and it steers the eyes. Help that goes to the author first does no such
harm in the one trial I know. I found no study that asks *reviewers* questions to check their understanding, and none that measures walkthroughs written by a model with people, time and correctness together. My search
was short, so this is no proof that there is none.

## 3. Three proposals, best first

All are played by hand in [EXAMPLES.md](EXAMPLES.md) on two pull requests: **A** (pytest 13253) and **B** (this repository, 136). Two examples show the form. They prove nothing. Costs are estimates, from about
0.60 dollars for each task in an earlier experiment here (`experiment/explicit-intent`).

### 1. The author looks a second time, before the reviewer is asked

- **Problem**: at most two thirds of the comments on new code (66%) need nothing but the diff, and most of them change the code. The reviewer does work that the author could do.
- **Form**: one sentence to the writing agent: *"Before you ask for review, read every new function as a stranger would, try every example in the documentation, look for
  code the project already has, and fix what you find."* The reviewer sees no list, only better code.
- **Rival**: the sentence is itself the simplest rival. What it must beat is doing nothing; a second, separate model with a list of questions must then beat the sentence.
- **By hand**: it met 2 of the reviewers' 12 comments. It also had two mistakes in A that were merged and corrected three months later. It missed what the reviewer of B cared about most: six comments on repeated text in tests.
- **Measure, without a person**: 100 public pull requests newer than the model's training, at their first review comment. What share of the reviewers' comments that changed the code does the second look meet? What share of its other changes
  are right, judged without knowing which arm they come from? How much does it make worse?
- **Gain the test could detect**: about 8 points between two arms, if there are about 400 comments and one pull request's comments resemble each other a little.
- **Stop** after 30 pull requests if it meets fewer than 1 in 10 of those comments, or if more than half of its other changes are wrong or needless.
- **Cost**: about 40 dollars for the first 30, about 150 in all.
- **Chance**: 40% that the sentence meets at least 1 in 5; 20% that a separate model clearly beats the sentence.
- **What would change my mind**: many of its changes are needless. Then the reviewer reads *more* code.

### 2. Break each new line once, and tell the author what no test noticed

- **Problem**: 16% of the comments are about tests, and nobody can see from reading whether a new test would fail.
- **Form**: change one new line, run the new tests, put it back. The author gets the lines that nothing noticed. This is known as mutation testing.
- **Rival**: the sentence *"break each new line once and see whether a test fails"*, or a plain list of lines that no test runs.
- **By hand**: A: 4 breaks, 2 unnoticed, one of them perhaps harmless. B: 7 breaks, 2 unnoticed. One is real: the wait between two attempts can be deleted, today still, and all 65 tests pass.
- **Measure, without a person**: on 60 merged pull requests, how many unnoticed breaks are worth a test? Were such lines corrected later more often than others?
- **Gain the test could detect**: with about 360 breaks, the share is known to about 6 points either way.
- **Stop** after 20 pull requests if fewer than 1 in 3 unnoticed breaks is worth a test.
- **Cost**: about 40 dollars, and computer time.
- **Chance**: 30%. By my reading only 6 of the 33 comments on tests, in both groups together, are of this kind. It is more a way to miss less than to be faster.
- **What would change my mind**: reviewers' later corrections sit in such lines.

### 3. Three lines from the author: asked for, my choices, left out

- **Problem**: 15% of the comments (at most 20%) ask what one sentence could have said.
- **Form**: three lines at the top of the description. **Rival**: *"say what you were asked for and what you left out"*, which is nearly the same thing.
- **By hand**: it would have met 1 of 12 comments. The real description of B already had such a part. It named the gap that broke five weeks later, and no line comment took it up.
- **Measure**: needs a person. Give half of the pull requests here the three lines and count the questions.
- **Gain the test could detect**: poor. The number of comments differs so much between pull requests that even 400 of them would show a fall by *half* only two times in three.
- **Stop**: do not start it as an experiment. **Cost**: next to nothing in dollars, months of waiting.
- **Chance**: 10% of a gain that one could show. Write the lines if you like them. They save questions, not mistakes.
- **What would change my mind**: a count in which these questions are what costs reviewers their time.

**Is any of them worth it?** The first 30 pull requests of proposal 1, yes: cheap, no reviewer needed, and it can fail clearly. Proposal 2 only as part of the sentence in proposal 1. Proposal 3 not as an experiment. None is worth *building* yet.

### What needs a person, and what does not

- **Without**: whether a second look meets comments that people made; whether its changes are right; whether tests notice a break.
- **Only with**: whether a reviewer is faster, understands more, or misses less. With times as uneven as the number of comments here, that takes several hundred pull requests, or a trial with prepared mistakes and a few dozen reviewers.

## Limits

- One language model drew up the categories, judged every comment, played the author and wrote this. No person checked it.
- Comments show what reviewers wrote. They do not show what cost them time, what they thought, or what they missed.
- Only line comments on Python files. Talk in the general conversation is not counted.
- Well known open projects, mostly before code by agents was common. This repository, where agents write all code, looks different: more about the right place and what exists
  already (30% against 12% in the eight projects), and more that needs the whole project. But 40 comments, all by one person, are few; an independent judge did not find the second difference again.
- GitHub's interface was refused for the other projects, so comments come from GH Archive. Poetry had only 17 that fit.
