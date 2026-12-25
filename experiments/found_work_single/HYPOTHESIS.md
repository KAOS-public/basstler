# One agent in one go, told what the loop knew: what is claimed before anything is run

Written 2026-12-25, on main at `d7421c455`, before the agent is started. The text above the
line "Notes" is not edited afterwards; what is learned later is a dated note.

## Question

The loop of `experiment/found-work` (find, prove, repair, judge) made 11 changes at 519,000
tokens for each new change that two quick readers would merge. One agent told only "find,
prove and fix" made 11 at 135,000, but 5 were not new and they were worth less. The two did
not get the same task. Does **one agent in one go**, given

1. the finder's text of the loop, for bugs and for missing capabilities,
2. the record of what was found before, and
3. the titles of all open pull requests,

bring as much new and valuable work as the loop, at the single agent's price?

## What is run

- One agent, the same model as the old single agent, medium effort (the old record names no effort for the old single agent), with
  `data/prompts/single.txt`, in a worktree of its own. It stops at 11 changes, when it finds
  nothing more worth a person's time, or is stopped at 2,500,000 tokens. Nobody helps it.
- The prompt also holds the 11 titles of the old single agent, which were "found before" too, and
  the list of work in progress on branches. Every third problem is to be a missing capability, as
  every third round of the loop was. The limit of 11 is told to it; the old one was stopped from
  outside.
- Each change is checked for "new" against main, the record, the list in the prompt and the open
  pull requests, by title, file and keyword. The answers are new, not new, could not check.
- Two fresh quick readers score every change with the old text (`data/prompts/reader.txt`). The
  lists mix them with the loop's 11 old changes, unmarked, so the old scores can be held
  against what today's readers give the same changes.
- Five changes are drawn: `random.Random(20261225).sample(range(1, n + 1), 5)` over the n
  commits in order, sorted afterwards. Each gets one fresh close reader who runs things
  (`data/prompts/close_reader.txt`) and says FIT or NOT FIT.

## The numbers that decide

| | claim | the loop | the old single agent |
|---|---|---|---|
| N1: not new | at most 1 of 11 | 0 of 12 findings | 5 of 11 |
| N2: mean worth, 0 to 3, two quick readers | at least 2.2 | 2.27 | 1.73 |
| N3: fit to land after a close read, no must-fix | at least 3 of 5 | 2 of 5 | not read closely |
| N4: tokens for each new change | at most 200,000 | 472,000 | 135,000 |

- N1: with fewer than 11 changes the limit is still 1. "Could not check" is reported on its own
  and N1 is given both ways.
- N4 counts as `data/costs.json` did: the tokens the agent reads for the first time or writes
  (new input, input written to the cache, output), not repeated reading, up to the last
  change; divided by the new changes. The loop's 472,000 is for each change, all of them new;
  the old single agent's 135,000 for each new one. The 519,000 above is for the 10 of 11
  both readers would merge; that share is reported too. The whole number is given as well, and
  beside it what the readers cost, who were left out on both sides before.

All four can be measured.

## What follows from it

- **A standing way of working**: all four hold. Even then each change is read closely before a pull
  request is opened, since N3 allows 2 of 5 to be unfit.
- **Drop the idea**: any one of these: 4 or more changes not new; mean worth at or below 1.73, the
  old single agent's; at most 1 of 5 fit; more than 472,000 tokens for each new change.
- **In between**: not a standing way of working. The report names the number missed and what one
  further run would have to change; the changes found fit may still land.
- If the agent says "nothing" before 11 changes, that is reported as a result of its own. It has
  never been seen.

## What the numbers can carry

One run, at most 11 changes, 5 read closely. With 5, three fit is compatible with a true share
anywhere from about 15% to 95%. The session that leads the run also writes the report, and all
readers are agents that may share one taste. The old changes were read closely by somebody else
under a text that is not the one here, so 2 of 5 is a rough mark, not a measured rival.

## Notes

### 2026-12-25, one wording changed

"What is run" named the model; it now says "the same model as the old single agent", since no pushed
file names one. Nothing else above this line is changed; the agent had been started, and had
made no commit.
