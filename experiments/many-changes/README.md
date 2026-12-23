# Many changes: does checked knowledge keep a project correct for longer?

One coding agent changes the same small program 21 times. Every change is a fresh session that sees only the project folder and the new requirement. Four ways of working are compared. The branch is an experiment and is never merged.

| arm | what the agent gets |
|---|---|
| **A** alone | an ordinary instruction file (`arms/A`) |
| **N** note | A and one more sentence: each requirement comes "to someone who has seen none of the earlier ones and can see only this folder". It does not ask for anything to be written |
| **B** text | also a file `statements.md` where the agent keeps every rule and design decision as text, and a reminder at the end of each session to compare the program with it |
| **C** checked | the same statements as Python files with cases that run the program; a program checks them at the end of each session and refuses the change when one fails |

## Result
Follows when the third repeat has ended.

## What this does not show
- All chains were written by the assistant that also built the checker, because access to the public tasks was refused (below). Rules "for every command, also those added later" make up much of them. That favours N, B and C over A more than an average project might.
- The harder chains were chosen after the first ones proved too easy for the plain agent. Their one-chain pilot had already shown N without a fault, so little room was left for a difference between B and C, and the protocol said so before the first counted run.
- The programs are small (450 to 650 lines of code without tests), the rules fit in a few pages, and one model at one setting was used.
- "Not shown" is not "no difference": with 3 runs per project and arm, a halving of a few mistakes would mostly be missed.
- The network was not cut off. A search through the transcripts found no use of it (see "Checks").
- The requirement about `before` (rooms2, 3) has only one example, which invites a misreading. The numbers are given with and without it.
- The rule about stages was added a few minutes after the start (see `PROTOCOL.md`). It changed nothing in the end: all arms ran three times.
- What published benchmarks have that these chains lack: larger programs or real repositories, other models, more hidden tests per step, and requirements written by others. There, agents do get worse from step to step (`LITERATURE.md`).

## Recompute every number
Python 3.11 or later, standard library only, from this folder:

```
python3 harness/analyse.py results/counted    # all measures, ranges, exact permutation tests; writes summary.json
python3 harness/details.py results/counted    # every fault, the numbers without the shape of `before`, notes nobody asked for
python3 harness/caught.py results/counted     # old cases that failed during a session of C and were later passed unchanged
python3 report/build.py                       # the page, from summary.json
harness/recheck.sh results/counted/ledger2-A-1  # run the hidden scenarios again on every saved step of one run
```

`caught.py` gives candidates only. Each was read by hand, because a case can also fail through a mistake in the case file, or in the middle of an edit.

## Layout
- `LITERATURE.md` what is already published; `PROTOCOL.md` the plan, pushed before the first counted run, with every later change
- `projects/` requirements, reference programs, hidden scenarios. `ledger2`, `rooms2`, `tracker2` are the compared chains; `ledger`, `rooms`, `tracker` the first, easier ones
- `arms/`, `reminder/` (B), `checker/` (C) what the agent sees
- `writers/` how other sessions wrote the hidden scenarios, the cross-check, every repair
- `harness/` runs, isolation, scoring, analysis
- `results/counted/<project>-<arm>-<repeat>/`: `record/` the numbers and verdicts of each step, `talk.jsonl.xz` what the agent wrote and did, `program.bundle` the history of its program (one commit per step), `program/` the last state
- `results/pilots/` runs that do not count: `*-A-pilot1`, `*-B-pilot1`, `*-C-pilot1` the first chains (B and C were stopped at steps 12 to 15, because these chains left no room); `*2-A-pilot3` and `*2-N-pilot2` the harder chains; `*-whole*` one agent that got all requirements at once. Inside the records of `*2-N-pilot2` the arm is still called `A` and the repeat `pilot2`: they ran before that wording became an arm of its own

## Refused by the permission system
Nothing of this was worked around.
- Reading the public tasks of SlopCodeBench (`SprocketLab/scb-problems`): asked twice, refused twice. They would have been the first choice.
- Installing StaminaBench. It was not used.
