# Many changes: does checked knowledge keep a project correct for longer?

One coding agent changes the same small program 21 times. Every change is a fresh session that sees only the project folder and the new requirement. Four ways of working are compared. The branch is an experiment and is never merged.

| arm | what the agent gets |
|---|---|
| **A** alone | an ordinary instruction file (`arms/A`) |
| **N** note | A and one more sentence: each requirement comes "to someone who has seen none of the earlier ones and can see only this folder". It does not ask for anything to be written |
| **B** text | N and a file `statements.md` where the agent keeps every rule and design decision as text, and a reminder at the end of each session to compare the program with it |
| **C** checked | N and the same statements as Python files with cases that run the program; a program checks them at the end of each session and refuses the change when one fails |

## Result
36 chains: 3 programs, 4 arms, 3 repeats, 21 changes each. Mean per chain, lowest to highest in brackets. A fresh judge tried to prove the result wrong: `judge/REPORT.md`, unedited, and `judge/ANSWER.md`, what was corrected and what was not accepted.

| | A alone | N note | B text | C checked |
|---|---|---|---|---|
| different faults after change 21 (main measure) | 5.0 (2 to 10) | 0 (0 to 0) | 0 (0 to 0) | 0.44 (0 to 3) |
| the same without the shape of `before` | 4.3 (1 to 10) | 0 (0 to 0) | 0 (0 to 0) | 0.11 (0 to 1) |
| causes behind the faults, coded by hand by the judge | 2.4 (1 to 4) | 0 | 0 | 0.22 |
| failing hidden scenarios after change 21, % | 17.3 (1.0 to 39.6) | 0 | 0 | 3.4 (0 to 29.9) |
| dollars at list price | 3.03 (2.80 to 3.49) | 3.26 (3.09 to 3.59) | 6.74 (6.04 to 7.50) | 7.39 (6.97 to 8.24) |
| cost of the last five changes against the first five | 2.2 times | 2.1 times | 2.4 times | 2.9 times |
| lines of code touched per change | 63 (55 to 73) | 63 (51 to 76) | 58 (48 to 72) | 49 (45 to 55) |

Main measure, exact permutation test within projects, two-sided; differences for ledger2, rooms2, tracker2:

| comparison | differences | p | |
|---|---|---|---|
| C against B (the checking) | 0, +1, +0.33 | 0.5 | not shown |
| B against A (sentence and text) | -8, -4, -3 | 0.0003 | shown |
| C against A (sentence and checks) | -8, -3, -2.67 | 0.0005 | shown |
| N against A (the sentence) | -8, -4, -3 | 0.0003 | shown |
| B against N (the text file) | 0, 0, 0 | 1 | not shown |

The unit of this test is the run, exchanged only within a program, as fixed in the protocol. So p speaks about these three programs. With the program as the unit there are only three pairs, and an exact test cannot go below 0.25; what remains is the same sign in all three.

- **The sentence of N was enough to pass every hidden scenario. Neither the text file of B nor the checks of C on top added a gain that could be seen.** N and B were already without a fault, so C had no room to be better. These chains cannot say whether checks help where text fails.
- All 9 chains of N keep the rules in a file of their own (`README.md` or a requirements file); no chain of A has such a file (`details.py`). A did write many rules into docstrings and comments, though not all. The data cannot say whether the file helped or the extra care.
- **A fault counts once for each command in which it shows**, so one cause can count several times: in `ledger2-A-1` one error counts five times.
- **Passing every hidden scenario is not the same as having no mistake.** The judge found one that they do not ask for, in `tracker2-B-1` and `tracker2-N-3`: a user name of more than 12 characters that is only looked up is answered with `bad_value` instead of `unknown_user`. 49 more tests written by the judge: N and B pass all in 9 of 9 chains, C in 8, A in 3.
- C cost 0.65 dollars more per chain than B (p = 0.009). It touched fewer lines of code per change (p = 0.004), but this is one of many further measures, for which the protocol makes no claim.
- **What the checks caught.** One break of old behaviour was found in 9 chains: `ledger2-C-1`, change 15. Moving holds into a shared class broke `hold`; two old cases failed and the agent repaired it. The other entries of `caught.py` are no such breaks: `ledger2-C-3` 15 and `tracker2-C-2` 18 are unfinished edits of a wanted change, `tracker2-C-2` 16 is a mistake in the case file. 44 more old cases failed and were rewritten or removed; all of them were read, and each follows a wanted change.
- **What they missed.** `rooms2-C-1`, change 5: `set_gap` answers `before` with `{"minutes": 0}` instead of `0`, and the case written for it demands just that. `tracker2-C-2`, change 19: `inbox` lists the notices of a `bulk` in the wrong order.
- Most faults of A are old rules not applied to a new command, not working code that was broken. Only one chain (`tracker2-A-3`, 9 scenarios) failed scenarios that had passed before.

## What this does not show
- All chains were written by the assistant that also built the checker, because access to the public tasks was refused (below). Rules "for every command, also those added later" make up much of them. That favours N, B and C over A more than an average project might.
- The harder chains were chosen after the first ones proved too easy for the plain agent. Their one-chain pilot had already shown N without a fault, so little room was left for a difference between B and C, and the protocol said so before the first counted run.
- N became an arm because it did well in a pilot on these same programs. The counted runs repeat that; they do not test the sentence on new programs.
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
- `judge/` the independent check of the result and the answer to it
- `harness/` runs, isolation, scoring, analysis
- `results/counted/<project>-<arm>-<repeat>/`: `record/` the numbers and verdicts of each step, `talk.jsonl.xz` what the agent wrote and did, `program.bundle` the history of its program (one commit per step), `program/` the last state
- `results/pilots/` runs that do not count: `*-A-pilot1`, `*-B-pilot1`, `*-C-pilot1` the first chains (B and C were stopped at steps 12 to 15, because these chains left no room); `*2-A-pilot3` and `*2-N-pilot2` the harder chains; `*-whole*` one agent that got all requirements at once. Inside the records of `*2-N-pilot2` the arm is still called `A` and the repeat `pilot2`: they ran before that wording became an arm of its own

## Refused by the permission system
Nothing of this was worked around.
- Reading the public tasks of SlopCodeBench (`SprocketLab/scb-problems`): asked twice, refused twice. They would have been the first choice.
- Installing StaminaBench. It was not used.
