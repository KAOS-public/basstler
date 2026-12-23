# Decide ahead: report

**Result: drop the command and the rule.** Rules could not tell which questions need the
user.

## The problem

Sessions stop to ask, naming the option they recommend. Often that is the answer, but nobody
knows beforehand when it is not.

## The idea

Sort a question before it is asked: **decide** (do it, write it down), **start** (do it, ask,
undo if need be) or **wait** (always for merging, access, deletion and the like).

## Try it

- Open `questions.html`: the 197 past questions by kind, with filters and links.
- `basstler orchestration decide-ahead "Which name?" --recommended "branch" --other "head"`
  prints the kind and how to overrule it.
- `RULE.md` is the plain rule in words. It is not recommended.
- `python -m experiments.decide_ahead.measure` recomputes the numbers from `data/`.

## The data

The plans hold no question with a recommendation, so the data is review threads: 197
questions, of which **40** have a recommendation and an owner's answer that can be seen, the
least needed. As a second source, 222 decisions that sessions took themselves and wrote in a
pull request's description.

The rules were settled on the older half and tested once on the newer. Ranges are 95%.

## Measured against the numbers committed first

| Claim | Needed | Found | |
| --- | --- | --- | --- |
| The recommended option is taken | 80% | 26 of 40, 65% (50% to 78%) | refuted |
| Of what goes ahead, few are overruled | at most 5% | 6 of 19, 32% (15% to 54%) | refuted |
| Undoing is faster than waiting | in 80% | 5 of 8 | refuted |
| The rules beat the plain rule | by 5 points | both 6 of 19 | refuted |
| Decisions sessions took themselves hold | at most 5% overruled | 3 of 222, 1.4% | holds |
| The rules find those 3 | twice their share | none of the 3 | refuted |

- A judge who read all 40 threads counts 24 to 27 taken, not 26.
- Counting every known end, as also promised, 32 of 133 were changed (24%).
- "Both 6 of 19" says little: the settled rules made none of the 19 newer questions wait, so
  both had to score the same.
- 3 of 222 is a lower bound. Of the 25 decisions that drew a comment, 3 were changed.

## What else it shows

- **The waiting seen is small.** About 40 hours over two months, for 12 of 72 stated
  recommendations; 9 more, answered in chat, add about 15. The session may have done other
  work meanwhile. For 91 of the 163 questions with a recommendation, the session had already
  taken its option when it asked.
- **Sessions' own sense of what to ask works better than the rules.** What they asked was
  overruled in 35%, what they decided in 1.4%. The gap is partly due to the data: a
  description can be corrected later, and a thread is always about something the owner had
  just questioned.
- **basstler's list of choices kept for the user points the wrong way in these threads.**
  Those choices, mostly "here or in a later pull request?", were overruled in 6 of 27; the
  others in 8 of 13. Small and unplanned.
- **A request already made is no sign.** The recommendation did less than the owner had
  asked in 7 of the 14 overruled answers, but also in 18 of the 26 taken. The judge counts 5
  of the 14 where doing what was asked would have given roughly the final answer.

## What it does not show

- Whether a taken recommendation was agreed with or only trusted. There are signs of trust:
  in 8 questions the owner asked what the session recommends, and in one pull request two
  choices taken as recommended were later regretted.
- Anything about questions asked in the chat, which are not public and may be larger.
- Anything beyond one owner and one project. AI readers noted facts and answers
  separately. A second reader of 39 questions agreed on 29 to 39 of
  them, depending on the fact.
- The author had read 21 of the 40 answers before writing the hypotheses. In the newer
  half, 1 of the 10 the author had not read was overruled, against 5 of the 9 read. On the
  unread ones alone the 5% limit is not clearly broken, and ten are too few.

The command also has known flaws. Before anything is committed, it prints an undo command
with nothing in it, which git refuses. `decide-ahead "Merge it?" --recommended yes` answers
"start", because the never list only works when the caller passes `--subject`. The
experiment's scripts have no tests of their own.

## Recommendation

**Drop** the command, its rules and the 20-line rule. At most add two sentences, untested,
to `plugin/skills/pull-request-gathering.md` under "Before raising an open question": "If the
user's last comment plainly asks for something, do it. If you found a reason against it, give
the reason and ask."
