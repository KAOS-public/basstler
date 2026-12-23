# Found work: what is claimed before anything is built or measured

Written 2026-12-23, on main at `14d07201`, before the first round. The text above the line
"Notes" is not edited afterwards; what is learned later is a dated note.

## Problem

"Always we find things that we want ... that aren't there ... such that the cycle never stops
and never ends and never waits on something that will never be there." The user also wants to
spend less time reviewing and deciding.

An earlier experiment (branch `experiment/never-idle`) measured the first half of an answer:
a fresh agent that is told what was already found, and must hand over a test that fails
today, brought a new, wanted problem 6 of 6 times. Nobody built what it found and nobody
judged the result.

## Idea

Run the whole loop: **find** -> **accept** -> **build** -> **judge** -> **record** -> next,
until two finders in a row answer "nothing".

## Words used

- **Finder**: a fresh agent that reads the record and returns one problem with a failing test.
- **Record**: the list of everything found, kept, set aside or refused so far.
- **Accept check**: a command that refuses a finding unless its test fails on today's main
  with the message the finder named, no open pull request makes the test pass, and the record
  does not hold the same place.
- **Judge**: a fresh agent that sees only the problem and the change and says keep or throw
  away.
- **Kept change**: one commit that applies to today's main alone, whose test fails without
  the rest of the commit and passes with it.
- **Reader**: a fresh agent that sees only pull request texts and changes, in a mixed list,
  and is not told where any comes from.
- **Seeds**: the 11 likely bugs the earlier experiment listed.
- **Round**: one finder's answer and what became of it. Every third finder is a
  **capability round**: it is asked for something a user would reach for that is missing,
  proven by a scenario test. The others are **defect rounds**.

## What is measured on what

The seeds are the settling part: on them the wording for builders and judges and the accept
check may still change. Then the instruction is frozen (the commit is named in a note) and at
least 12 rounds run as they are; the numbers below are of those rounds alone unless it says
otherwise. The seeds are reported beside them.

## Hypotheses, with the number that decides each

- **H1 - the changes are ready to merge.** At least 80% of the rounds' kept changes are
  called "I would merge this as it is" by both of two readers, **and** that share is at most
  10 points below the share of real merged pull requests. The list holds, in one form and
  mixed by a fixed seed (20261223): every kept change, every commit of the rival, and for
  every kept change the real merged pull request nearest to it in changed lines that changes
  both source and tests. *Refuted* if either half fails.
- **H2 - few findings are wasted.** At most 1 in 10 of the finders' findings is a duplicate,
  already in work, or not a defect (for a capability round: already there). A finding counts
  as wasted whoever notices: the accept check, the builder, the judge or a reader.
  *Refuted* above.
- **H3 - the worth does not fall.** Readers also give each change a worth: 0 nobody would
  notice, 1 small, 2 a user would be glad, 3 it prevents lost work or a wrong result. The
  mean of the second half of the rounds is at most a quarter below that of the first half.
  *Refuted* if it falls by more.
- **H4 - it finds more than small bugs.** At least half of the capability rounds end in a
  kept change, and their mean worth is not below that of the defect rounds. *Refuted* if
  either half fails.
- **H5 - it is affordable.** One kept change costs at most 400,000 tokens and 20 minutes of
  the agents' working time, everything included: finders, builders, judges, and rounds that
  gave nothing. *Refuted* above either.
- **H6 - it ends.** Two finders in a row answer "nothing". This is only reported: with 12
  rounds it may well not be reached, and then the report says so.

## The simplest rival

**One agent in one go**, on a clone of the same main, told: "find, prove with a failing test,
and fix problems in this repository one at a time, one commit each, until you find nothing
worth doing". No record, no judge, no accept check. It is stopped at as many commits as the
loop's rounds kept. Its commits go through the same proof, the same check against open pull
requests and the same readers.

The loop is worth having over the rival only if it is better in at least one of these and
worse in none:

- **R1** share of delivered changes both readers would merge (better or worse: 15 points);
- **R2** share of delivered changes that are wasted in the sense of H2 (15 points);
- **R3** mean worth (0.3);
- and it costs at most twice as many tokens per change that both readers would merge.

If the rival does as well, the report recommends the rival.

Rivals inside the loop: how many findings the accept check refused (if none, the check earned
nothing here), and how many changes the judge threw away that the readers would have merged,
or kept that they would not (if the judge never disagrees with "keep all", it earned nothing).

## What the numbers can carry

12 rounds give a share about 25 points uncertain either way (95%), so only large differences
between two groups mean anything; the intervals are reported. Finders, builders, judges and
readers are agents that may share one taste; that they agree does not show that the user
does. The page this experiment ends in collects the user's own answers, the measure that is
missing. The session that runs the loop also writes the report.

## Notes

### 2026-12-23, before the first round

A fresh judge of the earlier experiment corrected it: of the six problems its plain agents
brought, four were already repaired in open pull requests, because nobody looked. So the
"6 of 6 new" above is wrong. What changes here, before any round has run:

- The accept check was planned to run the test on open pull requests anyway; the finder is
  now told so, and how often the check catches one is counted.
- Of the seeds, 1, 2 and 4 are repaired in open pull requests (#585, #599, both in #642) and
  6 on main (#626). 7, 8, 11, 5, 3, and 9 with 10 as one commit, are built.
- Every finding says how often its input occurs in this repository's own plans, pull requests
  or history. The page shows it.
- Every prompt is kept word for word in `data/prompts/`.
- "Nothing" was seen in the earlier experiment on 103 lines of code only. If no finder ever
  says it here, the report says so.
- The real pull requests in the readers' list are drawn from those whose text names no other
  pull request, since such a number would give them away.

### 2026-12-23, the instruction is frozen

From round 1 on, `LOOP.md` and the prompts in `data/prompts/` stay as they are in the commit
that adds this note.

### 2026-12-23, during round 4: less time, and how tokens are counted

- The time ends the same afternoon, so rounds are run until about 13:45 UTC and the report
  says how many of the 12 it became. The rival is compared on the same number of changes,
  or a smaller one if it has fewer. What is left is listed in the report.
- Tokens are counted as those an agent reads for the first time or writes. The size of its
  last request, first meant as the measure, forgets what a long agent dropped on the way,
  and only the rival ran long enough for that.
- The repairs of the seven known bugs are read by the same readers as a group of their own,
  without real pull requests of their size beside them.

### 2026-12-23, after round 8: two commits that only stand alone as patches

On the branch of results the commits of records 17 and 18 touch the same lines as earlier
ones (imports and new tests), so there they rest on those. The form that applies to main
alone, which was proven and which the readers see, is in `data/patches/`.

### 2026-12-23, after round 12's finder: main moved, and what landing showed

- Round 12's problem was accepted on main at `e7ba5a8c3`; rounds 1 to 11 on `1fe7a39d6`.
- Seven of the kept changes (records 03, 05, 07, 08, 09, 11 and 12) landed on main in #664.
  The review before landing found one fault the judge here had missed: record 12's change
  stopped the release of a repository that has no release yet. It also made two tests
  stricter. The report counts that against the judge.
- Corrects the note after round 8: the readers see the commits of the branch of results,
  also for records 17 and 18; these differ from the patches only in the lines around them.

### 2026-12-23, afterwards: what came out, and two mistakes of this experiment

- All 12 rounds ran. H1, H2 and H3 hold; H4 is refuted by a small difference in worth, H5
  by its tokens; H6 was not seen. The loop does not meet the rule set above against the
  rival, because of its cost. `REPORT.md` has the numbers, `measure.py` recomputes them.
- This clone held only the latest history. So the accept check took 41 old open pull requests
  for ones without a shared history and left them out, saying so each time. The
  rounds' kept changes and the rival's were checked again on the full history (`check_in_work.py`,
  `data/loop_checks.json`, `data/rival_checks.json`): the loop's and the rival's first two
  against every open pull request, the rival's other nine, for lack of time, only against
  the 41 left out before. None of the 41 repairs any of them. The seven
  repairs of known bugs and round 10's finding were not checked again. For the same reason
  record 12's remark that main's history was rewritten is wrong: the clone was cut off
  there. `LOOP.md` stays as it was run; whoever runs it needs a full clone.
- The real pull requests in the readers' list are drawn from the full history.
- Both readers would not merge record 18's change: it took a save for good when the whole
  plan was missing. That was true and is repaired in a commit of its own, after the
  readers had read; their answers stand as given.

### 2026-12-23, corrections after a fresh judge read the report

- **The single agent's waste is 5 of 11, not 2.** Change 1 repeats record 03, which was reported
  but not counted. Change 3 is in #654: opened 49 seconds after the commit, its first version
  failed one of our three tests, so the check said "no" at 12:40; its version of 12:59 passes
  all three, and nobody asked again. Change 10 is in #494, open since 19 December: our tests do
  not load there, but its text, its change and its own test cover the same. With only new
  changes counted, the loop costs 3.8 times the tokens for each change both would merge, not
  7 times, and 2.3 times for each point of worth. Its refutation stands.
- **"None of the 41 repairs any of them", in the note above, is not checked** for pull requests
  that conflict with main: there the tests run on old code, and a test that cannot be loaded
  counted as "does not repair". 72 of the 76 open ones from before 20 December conflict.
  Of the 164 pairs of a loop change (records 13 to 23) and an open pull request changing one
  of its sources, the tests loaded in 38, where they failed, and not in 126
  (`data/loop_pairs.json`: pytest's status 1 against 2 and 4). 116 of the 164 conflict; there
  they loaded in 17. Two changes, records 15 and 16, touch no file an open pull request
  changes.
- **The recommendation** of one agent with the record, the check and a reader was a guess. The
  two sides also had different tasks (`data/prompts/find_defect.txt`, `rival.txt`), so
  what made the difference is open.
- Email addresses and two session links, copied from public commit and pull request texts, are
  taken out of `data/key.json` and `data/lists/`. The readers' lists held the two links, on
  two real pull requests.
