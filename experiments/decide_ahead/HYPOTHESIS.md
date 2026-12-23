# Decide ahead: hypotheses

Written 2026-12-23, before the rules, the command or any result. Later changes are dated
notes at the end; nothing above them is edited.

## The count, before anything else

Can basstler's public history carry this experiment? Barely, and not from the plans.

| Source | Questions | With a recommendation | ... and a known answer |
| --- | --- | --- | --- |
| Plans and roadmaps, all 2,831 commits of the notes branch | 28 lines that mark an open choice, in 13 plans | 0 | 0 |
| Review threads: comments a session wrote (1,456 comments, 234 that might ask, 197 that do) | 197 | 157 | 40 where the owner's word is seen, 34 more where the session simply went on |
| Questions put in the chat with the session | not public | - | - |

"The owner's word is seen" means the owner answered in the thread (21) or a later comment
of the session reports the answer given in the chat (19). For 92 questions no answer is
visible at all.

So the sample is 40, exactly the lowest number at which the experiment was to go on. That
narrows the claim: 40 answers can show a rate of about 80% to within some 12 points, but
cannot prove an error rate of 5% (no error in 20 questions still allows 14%). So a second
source is added, a decision that was made and later changed or held:

- 253 decisions that sessions took *themselves* and wrote in the pull request's
  description under "Decisions" or "Assumptions", in the 61 pull requests the owner then
  commented on. Those marked there as made with the owner are left out (194).

Its flaw: descriptions are edited later, so a decision the owner changed may be gone from
the text. The rate of changed decisions is a lower bound.

## The problem

Sessions stop and ask, each time naming the option they recommend. Many answers are that
option. Nobody tells beforehand which few are not, so all of them wait.

## The idea

Sort a question before it is asked: **decide** (take the recommended option, write it
down), **start** (begin with it on a branch, ask, go back if the answer differs) or
**wait**. The rules use facts known when the question is asked, listed in
`FACTS_GUIDE.md`. First version, to be settled on the older questions only:

1. wait, if the choice concerns merging or approving, a review, access, publishing,
   deleting what cannot be restored, spending, or somebody else's repository. No later
   rule can lift this one;
2. wait, if nothing is recommended, only the owner can know the answer, or going back is
   impossible or reaches other pull requests;
3. wait, if basstler already reserves the choice to the user (scope, a new dependency, an
   exception to a rule);
4. decide, if a rule of the project already picks the option, or only code no user meets
   differs;
5. start, otherwise.

## Hypotheses, and what refutes them

"Newer" is the part after 2026-11-18 10:35 UTC, tested once.

- **H1, recommendations are taken.** In the 40 answered questions the recommended option was
  taken in at least 80%. Refuted below 80%.
- **H2, the rules sort.** On the newer questions, at least half go to *decide* or *start*,
  and at most 5% of those were answered differently. Refuted if fewer than half do, or if
  two or more of those were answered differently. With at most one, it is *not refuted*, not
  proven: the sample is too small.
- **H3, going back is cheap.** Where the owner chose differently, the time from the answer to
  the session's "done" was shorter than the time from the question to the answer, in at
  least 80% of the cases.
- **H4, the rules beat the plain rival.** On the newer questions, against "always start with
  the recommended option unless it is on the never list" (rule 1 and no recommendation):
  the same share or less answered differently *and* at least 5 points fewer of them, while
  giving up at most 10 points of the questions started. Refuted otherwise; then the plain
  rival is recommended.
- **H5, sessions' own decisions hold.** Of the 253 written-down decisions, at most 5% were
  changed by the owner. And the rules' *wait* holds a larger share of the changed ones than
  of the others, at least twice as large. Refuted otherwise.

A second rival, measured too: what basstler already does, its list of decisions reserved to
the user (`basstler orchestration delegation`), with everything else started.

## What cannot be known

- An owner who takes the recommended option may have read it and agreed, or only trusted
  it. Signs looked for: the owner asked "what do you recommend?" and took that; a taken
  recommendation the owner later regretted or had changed.
- The sample holds questions asked in review threads, about code already written. Questions
  asked in the chat before work starts may be larger and answered differently.
- The waiting time in a thread is not idle time: the session may have worked on something
  else, and the pull request waited for its review anyway. It is an upper bound.
- One owner, one project.

## Who has seen what

Before this file was written its author had read 36 threads with their answers, to see what
the data is; 9 of them are among the newer 35 with an answer. So that part is not
unseen. Guards: the facts are noted by a reader who sees no answers, the answers were noted
by another reader and stay unread until the rules are settled, and the result is also
given without the threads the author had read.

## Notes

**2026-12-23, rules settled on the older half; the newer half not looked at yet.**

- *What the older half shows.* The owner took something else in 8 of 21 answered
  questions, far from the hoped 20%. No fact in `FACTS_GUIDE.md` tells these apart. The
  first rules do worse than chance: what they let go ahead was changed in 5 of 6 cases,
  while the choices basstler reserves to the user (mostly "here or in another pull
  request") were changed least, in 3 of 15.
- *Settled rules*, now the command's (`question_sorting.py`): wait on the never list,
  without a recommendation, when only the owner knows, or when it cannot be undone;
  **decide** when the recommended option only leaves work to another pull request and no
  user meets the difference; **start** otherwise. The one lead behind *decide* is weak: 3
  of 20 changed against 16 of 50. The first rules stay in the measurement.
- *An answer that leaves no trace.* When a session had already taken the option it
  recommended, an agreeing owner often just resolves the thread. Counting visible answers
  alone therefore makes the owner look more contrary than they are. A second count is
  added, "every known end": such an option that landed with its pull request held. H1, H2
  and H4 are still judged on the 40 answers where the owner's word is seen, as committed;
  the second count is given beside them.
- *Correction.* The table above counts by the reader of the answers; by the blind reader
  of the facts a few recommendations are classed differently. The measuring script uses
  the blind reader's.
- 222 of the 253 written-down lines are choices; the other 31 state facts and are left out
  of H5.

**2026-12-23, tested once on the newer half.** The rules were pushed (commit `88b296d8`)
before this half was read.

| Hypothesis | Needed | Measured | Verdict |
| --- | --- | --- | --- |
| H1 | 80% taken | 26 of 40 (65%) | refuted |
| H2 | half go ahead, at most 5% of them changed | 19 of 19 go ahead, 6 changed (32%) | refuted |
| H3 | redone faster than waited in 80% | 5 of 8 | refuted |
| H4 | 5 points fewer changed than the plain rival | the same 6 of 19 | refuted |
| H5 | at most 5% changed; *wait* holds twice its share of them | 3 of 222; none of the 3 is in *wait* | first part holds, second refuted |

- H3 is counted over both halves (3 of 3 older, 2 of 5 newer); no rule was settled on it.
- All 14 answers noted as "something else" were read again: the notes are right. Two of
  them, 4304840781 and 4306550173, are one question asked twice, so it is 13 of 39
  distinct questions.
- *Seen only afterwards, so not a result:* in 7 of the 14 the owner's comment had already
  asked for something, and the session recommended leaving it as it was.
- *Correction.* Commit `88b296d8` was pushed with findings of `basstler code-rules check`
  in the experiment's scripts, missed because its exit status was hidden. Fixed in the next
  commit; no number changed.

**2026-12-23, report corrected after a fresh judge read all 40 threads.** Added the judge's
counts, the every-known-end count and the newer unread half; dropped "asked already" as a
sign; bounded the waiting and 3 of 222 correctly; the plain rule is no longer recommended.
