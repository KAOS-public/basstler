# Decide ahead: report

**Result: drop the command.** Rules could not tell which questions need the user. A plain
rule, "start with what you recommend unless it is on the never list", did exactly as well.

## The problem

Sessions stop to ask, and each question names the option they recommend. Often that is the
answer, so the wait looks needless. Nobody knows beforehand when it is not.

## The idea

Sort a question before it is asked: **decide** (do it, write it down), **start** (do it, ask,
undo if the answer differs) or **wait**. Merging, reviews, access, publishing, deletion,
spending and other people's repositories always wait.

## Try it

- Open `questions.html`: the 197 past questions by kind, with filters and links.
- `basstler orchestration decide-ahead "Which name?" --recommended "branch" --other "head"`
  prints the kind, the reason, what undoing costs and the line to overrule it.
- `RULE.md` is the plain rule in words, for use without the command.
- `python -m experiments.decide_ahead.measure` recomputes the numbers below from `data/`;
  `python -m experiments.decide_ahead.page` rebuilds the page.

## The data

The plans hold no question with a recommendation, so the data is review threads: 197
questions, of which **40** have a recommendation and an owner's answer that can be seen. That
was the least the experiment needed. As a second source, 222 decisions that sessions took
themselves and wrote in a pull request's description.

The rules were settled on the older half and tested once on the newer. The ranges say where
the true share lies with 95% certainty.

## Measured against the numbers committed first

| Claim | Needed | Found | |
| --- | --- | --- | --- |
| The recommended option is taken | 80% | 26 of 40, 65% (50% to 78%) | refuted |
| Of what goes ahead, few are overruled | at most 5% | 6 of 19, 32% (15% to 54%) | refuted |
| Undoing is faster than waiting | in 80% | 5 of 8 | refuted |
| The rules beat the plain rule | by 5 points | both 6 of 19 | refuted |
| Decisions sessions took themselves hold | at most 5% overruled | 3 of 222, 1.4% | holds |
| The rules find those 3 | twice their share | none of the 3 | refuted |

## What else it shows

- **There is little waiting to save.** At most about 40 hours over two months, and the
  session may have done other work meanwhile. For 91 of the 163 questions with a
  recommendation, the session had already taken its option when it asked.
- **Sessions' own sense of what to ask works better than the rules.** What they asked was
  overruled in 35%, what they decided in 1.4%. The gap is partly due to the data: a
  description can be corrected later, only 25 of the 222 decisions drew any comment, and a
  thread is always about something the owner had just questioned.
- **basstler's list of choices kept for the user points the wrong way in these threads.**
  Those choices, mostly "here or in a later pull request?", were overruled in 6 of 27; the
  others in 8 of 13. The sample is small, and nobody planned this comparison.
- **Many overruled answers had been given already.** In 7 of the 14 the owner had asked for
  something and the session recommended leaving it. Seen afterwards, not tested.

## What it does not show

- Whether a taken recommendation was agreed with or only trusted. There are signs of trust:
  in 8 questions the owner asked what the session recommends, and in one pull request two
  choices taken as recommended were later regretted.
- Anything about questions asked in the chat, which are not public and may be larger.
- Anything beyond one owner and one project. Kinds and answers were noted by AI readers; the
  reader of the facts did not see the answers. A second reader of 39 questions agreed on 29
  to 39 of them, depending on the fact.
- The author had read 21 of the 40 answers before writing the hypotheses. On the 19 others,
  6 were overruled (32%), so the result is the same.

The command also has a known flaw: before anything is committed, it prints an undo command
with nothing in it, which git refuses. The experiment's scripts have no tests of their own.

## Recommendation

**Drop** the command and its rules. Keep the plain rule only as a trial, as one small pull
request: the text of `RULE.md` in the instructions sessions already get, about 20 lines.
Judge it by how often such a step is overruled; if that stays near one in three, asking first
costs about the same and the rule can go.

Refused commands: none. Not done on purpose: the session start asked to attach the plan
site's repository, which this experiment was not allowed to do.
