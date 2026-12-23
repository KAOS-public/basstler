# Step 1: what is already published

Everything below was opened on 23 December 2026. "Full text" means the whole HTML paper was read, without the pictures.

| Work | What it is | What it found | Read |
|---|---|---|---|
| [SlopCodeBench](https://arxiv.org/html/2603.24755) (v2, NeurIPS 2026) | 36 problems, 196 steps, 3 to 8 steps each. The agent extends its own code, each step in a fresh session. Hidden tests for new and old behaviour | No model finishes a problem. The best model passes all tests in 14.8% of the steps. The share of core tests passed falls from 64.6% at the start to 35.5% at the end; cost per step grows 2.2 times. More instructions about quality give cleaner code but not more correct code, and the decline goes on. No arm used checks run by a program | full text |
| [EvoCode-Bench](https://arxiv.org/html/2605.24110v1) | 26 tasks, 5 to 15 rounds, tests of all rounds so far | The best model finishes 42% of the tasks in at least one of four tries. Pass rate falls from 47% in round 1 to 16% in round 8 (mean of 13 agents). It proposes checks between rounds but did not try them. No download address in the text | full text |
| [StaminaBench](https://arxiv.org/html/2606.19613) | Generated programs with up to 100 changes | Without test feedback the agents fail within about 6 turns; with detailed feedback and up to 10 retries the best one lasts 82 of 101 turns on average. No Claude model was tested. It does not separate text from checks | full text |
| [EvoClaw](https://arxiv.org/html/2603.13428v2) | 98 graded steps in 7 real repositories | Later steps are solved less often. Best score 38%. One example: 93% when each step starts from a clean state, 21% when the agent builds on its own work | full text |
| [ProjectGuard](https://arxiv.org/html/2603.17104v1) | A project brief, kept as text and given before each turn | With Claude Code it closes 90% of the loss from seeing a specification bit by bit; with Codex almost no gain. Text only, nothing checked; cost not reported | full text |

## What is missing
None of the works read compares the same model with (a) nothing extra, (b) the requirements kept as text and (c) the requirements checked by a program. That is the comparison made here.

## Why no public task set was reused
SlopCodeBench fits the question, but the permission system of this session refused access to its problems, twice. StaminaBench could be cloned, but the same system then refused to install and run it. Neither refusal was worked around; nothing from either set was used. So the chains were written for this experiment, in the same form as SlopCodeBench: a program used only through its input and output, a fresh session per step, hidden tests of new and old requirements.

Also looked at:
- [Steerability via constraints](https://arxiv.org/abs/2607.02389) (abstract only): a small reviewing model found 11 planted backdoors in 90.9% instead of 54.5% of the cases when the code base was built under checked constraints. It is about reviewing, not about extending a program.
- [A Gated Spec-Driven Workflow](https://arxiv.org/html/2611.05094v1) (full text): an observation of one workflow over 9 features, without a comparison group and without measuring correctness.
