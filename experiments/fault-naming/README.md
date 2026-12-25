# What makes a reader name the fault it misses today?

A plan. **No model has been called and nothing has been counted yet.**

A model that reads a merged change named 20 of 40 real faults in our [last test](../statement-alarm). Asked again about the 20 it missed, it named 2.
This test asks what helps it, for the same money:

| Way | What the reader gets |
|---|---|
| `plain-several` | nothing new, only more tries. Every other way has to beat this |
| `effects` | a list of what the changed functions newly do, worked out **without running the code** |
| `examples` | leave to run its own examples on the old and the new code |

The plan is in [`plan.yaml`](plan.yaml), the details in [`protocol.md`](protocol.md).

## What we looked at first, free of charge

Every case is in [`free-look/verdicts.md`](free-look/verdicts.md). The verdicts are by the planner, who knows the repairs, so they are generous.

**The program that lists effects stays in the test, but do not expect much.**

| | 20 missed faults | 20 found faults |
|---|--:|--:|
| the list shows the fault or its direct cause | 4 | 4 |
| it names the right function, not the fault | 13 | 7 |
| no help | 3 | 9 |

- As shipped it reads the whole project for only **20 of the 40** changes. For 11 it stops with an error, for 8 it needs more than 15 GB or is not done after 20 minutes, one was not tried.
- With four small guards, 22. With only the part of the project around the change, or only the changed files, all 40. For the changed files alone it takes 1 to 40 seconds, but then it cannot see what the rest of the project does: one of the 4 good hints disappears.
- For a whole project it takes 14 to 372 seconds a side, usually about 70, and 0.2 to 1.5 GB.
- Between two thirds and four fifths of all functions have a step it cannot follow.

**The program that tries many examples is left out.** It was the fourth way we had in mind: while the project's old tests run, it calls each changed function again, on both sides, with its arguments changed a little, and shows what differs.
It had something to compare in 35 of 40 changes, but showed the fault in **none** of the 20 missed ones and came near in 3. So no money is spent on it. This speaks against this simple version, not against every such program.

**What running needs.** An installed environment for each project (27 of 28 projects worked, 2.8 GB together), a box without a network, and from a second to about four minutes a side for up to six test files. All 50 faults of this test can be run. That is no surprise: they were chosen because a test shows them. Elsewhere it will be possible less often.

## Rule for leaving a way out before spending money

A list stays only if it shows the fault or its direct cause in more than 2 of the 20 missed changes. The rule was written down when a part of the numbers was already known.

## How small a gain can be seen

[`smallest_gain.py`](smallest_gain.py) plays the test 2,000 times with made-up faults:

| Faults named more | 10% | 12.5% | 15% | 17.5% | 20% | 25% | 30% |
|---|--:|--:|--:|--:|--:|--:|--:|
| 40 faults, once | .14 | .22 | .31 | .38 | .50 | .71 | .85 |
| 50 faults, once | .18 | .28 | .40 | .51 | .60 | .80 | .92 |
| **50 faults, twice** | .33 | .48 | .63 | .77 | **.84** | .95 | .99 |
| 50 faults, three times | .43 | .61 | .73 | .87 | .93 | .98 | 1 |

The last test could see 5 of 20 faults, 25%. This one sees about 19%: 9 or 10 of 50 faults. For the $80 of a third repeat it would be about 16%. More faults would help more than more repeats, but finding and proving new ones is dear.

## Cost

About **$219** if both ways go all the way, **hard stop $230**. About $27 if neither passes the gate, $107 if none is ahead after the first repeat.

## What we are unsure about

- **The list may be too weak.** It shows the fault in 4 of the 20 missed changes and the gate asks for 4. So `effects` passes only if naming the right function also helps. We do not know that.
- **Few projects.** fastmcp has 15 of the 50 faults. The numbers say little about other kinds of programs.
- **Small gains stay unseen.** A way that names 10% more would be missed in two of three such tests.
- **The size rests on guesses**: that half of all faults are hard, and how often the plain reader names hard and easy ones. They come from 20 to 40 readings.
- **Both sides in the folder.** Last time the reader saw only the old project and the change. The plain numbers may differ a little for that reason.
- **The planner knows the repairs.** Texts and grading go to helpers who do not, but the form of the list was made while looking at some of the changes.

## Files

- `free-look/effects/`: `read_side.py` reads one side of a change, `narrow.py` cuts the project down, `reader_list.py` (with `differ.py`) writes the list the reader gets.
- `free-look/examples/`: `run_cases.py` with `replayer.py` and `boxed.sh` is the left-out program and the box.
