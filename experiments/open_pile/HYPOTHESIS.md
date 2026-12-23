# The open pile: the hypothesis

Written 23 December 2026, 09:20 UTC, before anything was built and before any pull request was
sorted or read. This file is not edited afterwards; dated notes are only added at its end.

## The problem

The pile of open pull requests grows, and the user wants to spend less time on reviewing and
deciding. Recomputed from GitHub's record at 09:08 UTC today:

| | told to this experiment | recomputed |
|---|---|---|
| open on 5 November | 0 | 0 |
| open now | about 116 | 116, of which 114 are drafts and **36 were opened today** |
| changed lines they hold | over 140,000 | 148,851; half of them are below 438 lines |
| merged within a day, of those opened since 8 November | 56 % | 56 % (175 of 311) |
| still open after a week: merged in the week after | 8 % | 8 % (5 of 66) |

So the pile is two things: 38 pull requests younger than a day, which may still land by
themselves, and 45 older than two weeks, which hold 96,303 lines. None is between one and two
weeks old. That 95 % of the merge conflicts involve a pull request open for more than two weeks is
taken from the collision forecast experiment (391 of 411) and is not recomputed here.

## The idea

One command reads every open pull request and puts it into one of a few groups. Each group has one
action for all its members. Each line shows the evidence a script found.

## Words used

- **Own change**: what a pull request changes compared with the branch it is opened on.
- **Stacked**: opened on the branch of another open pull request. Its **root** is the pull request at
  the bottom of that chain, opened on `main`.
- **Settled together**: the pull request is in a group where one answer of the user settles all
  members (close them all, land them as one batch), or where no answer is needed because a session can
  do the work or the pull request only waits for another one. Splitting, rebuilding, dropping and
  open questions are answered one by one, so they do **not** count.
- **Answers left**: one for each group settled by one answer, and one for each pull request in the
  others.
- **Stuck**: still open 7 days after it was opened. **Quick**: merged within one day.
- **Simple rule**, for comparison: opened more than 14 days ago means close, otherwise keep.

## The hypotheses, with the numbers that count as success

Pull requests with an **even** number are used to settle the rules. Those with an **odd** number are
not looked at one by one until the rules are frozen in a commit; b, c and d are judged on them.
Neighbours in one stack fall on both sides, so the two halves are not fully independent.

| | Claim | Success |
|---|---|---|
| H1 | Most of the pile is settled together | at least 70 % of the open pull requests |
| H1b | The same without those that merely wait for another one, which are the easy part | at least 50 % of the others |
| H1c | Little is left to answer | at most 15 answers for the whole pile |
| H2 | A reader who studies a pull request without seeing its group chooses the same group | at least 90 % of 25 drawn at random (23 of 25) |
| H2b | "Already there" is never wrong | 0 wrong among **all** members of that group |
| H3 | Applied to the past, 1, 2 and 4 weeks before the end, the rules name the right end | the mean of the hit rate on closed ones and the hit rate on merged ones is at least 75 %, and 10 points above the simple rule |
| H4 | One or two things known when work starts separate stuck from quick ones | the share of stuck ones differs by a factor of 2 or more, on both halves, and the marked ones are at least half of all stuck ones |
| H5 | The page says in ten seconds what to do about the pile | the heading and the actions of the three largest groups take at most 40 words (240 words a minute), and a reader who sees only the first screen names those three actions |

**What the right end is (H3).** Closed without merging: the rules proposed closing it, or rebuilding
or dropping it. Merged: the rules proposed anything else. Everything is read as it stood on that day:
`main`, the open pull requests, their heads and their checks. Only pull requests that ended more than a
week after they were opened can be asked. Of the 31 closed without merging that is about 18, and of the
merged about 11, so H3 rests on few cases whatever comes out. Several of the closed ones were closed on
the same days, so they are not independent either.

**Who reads (H2, H5).** A model started fresh for the purpose. It gets the group descriptions, the
repository and GitHub's public record, but neither the command nor its answer. A disagreement counts
against the rules even when they turn out to be right; that case is reported beside it.

## What refutes it

- H1: fewer than 70 % settled together. Then the pile needs reading, not sorting.
- H1b fails while H1 holds: the command mostly says "wait", and that is said first in the report.
- H2: 22 of 25 or fewer. H2b: a single pull request called "already there" that holds something `main` or
  the named pull request lacks.
- H3: the simple rule does as well. Then age is enough and the command is not needed.
- H4: no feature holds on both halves. Then no advice on starting work is given.

## Already seen when this was written

The two tables of numbers above, the list of heads, bases, dates and sizes, and the reports of the
experiments on batch landing, collision forecast, endless waits and plan forecast. No pull request's
content, checks or conflicts.

## Notes added later

**23 December 2026, 09:50 UTC: one number withdrawn.** The first section repeats from another
experiment that 95 % of the merge conflicts involve a pull request open for more than two weeks. That
says almost nothing: about 90 % of *all* the pairs compared there involve one. It is withdrawn, and
nothing here rests on it. The merge rates (56 % within a day, 8 % in the week after the first) stand.

**23 December 2026, 10:00 UTC: the rules are frozen in the commit that adds this note.** They were
settled on the even-numbered pull requests alone. No odd-numbered one has been looked at one by one,
with the exceptions named below.

The rules, asked in this order; the first that applies decides:

1. *Already there*: merging the change into `main`, or into another open pull request that is to land
   and merges cleanly, changes no file; or another open pull request holds all its commits and only
   collects others (it joins two or more, and at most a third of its lines are its own).
2. *Never merges*: its description says so before the first heading.
3. *Waits*: opened on the branch of another open one, or holding its commits.
4. *Overtaken*: opened on a branch that is not on `main` and has no open pull request; or more than 20 %
   of its lines **and** more than 50 lines conflict with `main`. Conflicts a script can redo, places
   where both sides only add lines, and files whose folder moved are not counted.
5. *Too large*: more than 1,500 changed lines (an hour at 25 lines a minute).
6. *A session can finish it*: a smaller conflict, or checks that failed, were stopped, never ran or are
   still running, or no change yet.
7. *Ready*: everything else.

Conflicts are decided by git's own merge in memory, never by a label or by what GitHub says of a
draft.

What was changed while settling: a rule for a base branch nobody opened (#328), the 50 lines (#314),
the order of 2 and 3 (#382), and what counts as a collection. For the last, three odd-numbered pull
requests were seen by their commit lists because even-numbered ones are part of them: #299, #381
and #495. #313 is known to share its base branch with #328.

*What the even half says about H3, so nobody is surprised:* over all three distances the rules and the
simple rule are level (both 72 %). Success on the odd half is not expected.

*H4, fixed now.* GitHub's record names only the *last* base of a pull request, and a base moves to `main`
when its parent lands. Read from it, every merged pull request looks unstacked, and the answer is
already in the question. So the position in a stack and the size are read from the recorded
branch moves instead: which open pull requests a branch held when it was opened, and its lines one day
later. On the even half, "built on another open pull request" got stuck in 26 of 29 cases against 10 of
85, "1,500 lines or more" in 16 of 24 against 20 of 90. Tested on the odd half: the first alone, the
second alone, and either of the two. The totals by size had been seen for both halves before; those by
stack position only for the even half.

*Readers for H2.* 25 of the odd-numbered open pull requests are drawn with Python's
`random.Random(20261223).sample`. Every reader gets the group descriptions of the page, the order of the
rules in words, the title, the description, and a clone to run git in, but not the command, its answer
or this file.

**23 December 2026, 10:20 UTC: tested, then two corrections.** The results in `REPORT.md` are those of
the frozen rules (commit `867855997`) unless a line says "corrected". Two things were changed after the
odd half had been seen, so nothing measured with them counts as a test:

- "Not for merging directly" now counts as a description that refuses the merge. The frozen rules
  missed it in #381 and therefore proposed closing #376 to #380 because #381 holds their commits, while
  #381 says that those five land one by one.
- A pull request that is too large now names another open one holding at least half of its lines. It
  stays in its group.

Some sentences on the page were reworded at the same time; no threshold and no order changed.

**H2 and the second half of H5 are not measured.** Both need a reader started fresh. Starting one was
refused by the permission system of this session, and it was not tried in another way. The question
(`reader_prompt.md`), the drawing and the comparison (`ask_readers.py`) are ready; the part that starts a
reader has never run.
