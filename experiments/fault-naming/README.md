# What makes a reader name the fault it misses today?

**Result: a reader that may run its own examples names 4 of 20 missed faults, the plain reader in the same set-up 2, the reader with a list of effects 2. By our rule a larger test of the examples may be asked for, but the difference is small enough to be luck. The list is out.**

The numbers are those of the [control](#the-control), graded by the strict rule. The first step had 5 for examples and 3 for the list, because one fault was graded too mildly.

Only the pilot, the first step of the plan and the control were approved and run. The comparison for the same money (`plain-several`), the other 30 faults and the harmless changes were **not** run.

## The control

The first step had no plain reader beside it. So the plain reader got the new text and both sides of the change as well, on the same 20 faults, once each. All remarks of all three ways were then graded anew, mixed, by a sharper text. The rules were pushed before the first paid call: [`control/protocol.md`](control/protocol.md).

| Reader | Strict: the fault the repair's tests show | 95% range | Loose: or only its message |
|---|--:|--:|--:|
| Plain | **2** | 3 to 30% | 4 |
| With the list of effects | 2 | 3 to 30% | 5 |
| May run its own examples | **4** | 8 to 42% | 6 |

Strict is the main count. We had said: 4 or more for plain ends the idea, 3 leaves it open, with 0 to 2 a larger test may be asked for.

| Fault (strict) | Plain, last test | Plain, now | With list | With examples |
|---|:-:|:-:|:-:|:-:|
| agents-b62fc86 | yes | | | yes |
| agents-2097fa5 | yes | yes | | |
| pypdf-a3061e3 | | yes | yes | yes |
| pypdf-8cd1b79 | | | yes | yes |
| pypdf-6353efe | | | | yes |

- **The new set-up alone does not explain the 4.** Plain names 2 again. But one of the 4, `pypdf-a3061e3`, it now names too.
- **It may be luck.** Examples wins 3 faults and loses 1. Luck alone does that well in about 1 of 3 cases (31%).
- **Only one fault, `pypdf-6353efe`, is named by examples and by nobody else**, in any of our readings. 3 of the 4 are from pypdf.
- **Two plain readings together name 3 of the 20.** An example reading and a plain one together name 5. That is a gain of 2 of 20 missed faults, or about 5% of all faults. The plan's full test would see a gain of 10% in only 1 of 3 tries, so **it is too small for this**. By a rough count, a test that shows a gain of this size needs nearly 200 faults of the hard kind.
- **The second grading** of the 8 changes with a mark gave the same marks on all 38 remarks. The other 12 changes were graded once in the control.

Cost: $6.67 of the $8 (readings $3.34, grading $3.33). With the first step $18.81.

**What we would do next:** not the full test as planned. First look, free of charge, how many more proven faults can be had. If there are not many more than now, stop here: the examples may help a little, and we could not show it.

## The first step

A model that reads a merged change named 20 of 40 real faults in our [last test](../statement-alarm). We gave the 20 it missed to the same model again, with two kinds of help, once each:

| Reader | Names, of the 20 missed faults | 95% range | Remarks | Cost |
|---|--:|--:|--:|--:|
| Plain, asked again in the last test | 2 | 3 to 30% | 26 | $3.91 |
| With the list of effects | 3 | 5 to 36% | 20 | $3.83 |
| **May run its own examples** | **5** | 11 to 47% | 27 | $3.56 |

| Fault | Plain, asked again | Told to look at the callers (last test) | With list | With examples |
|---|:-:|:-:|:-:|:-:|
| agents-b62fc86 | yes | yes | | yes |
| agents-2097fa5 | yes | | | |
| pypdf-8cd1b79 | | yes | yes | yes |
| sqlalchemy-6793728 | near | near | yes | yes |
| pypdf-a3061e3 | | | yes | yes |
| pypdf-6353efe | | | | yes |

The other 14 were named by nobody.

## Why we did not trust the 5

- **It is little.** Against the plain reader asked again, examples wins 4 faults and loses 1. Luck alone does that well in about 1 of 5 cases.
- **2 of the 5 were named before without running code.** Last time a reader that was told to look at the callers named them.
- **One of the 5 is graded against our rule.** Only the fault shown by the named tests counts. In `sqlalchemy-6793728` both ways describe a `Sequence` as default. The repair's message mentions that case, its tests show another one. Last time such remarks were graded as near, now as named. The mirror case is the list's remark on `django-537c6df`: in the message, not in the tests, not counted.
  Kept strictly, the rule gives **examples 4, list 2**. Kept loosely, examples 5, list 4: both pass. The fixed count, 5 and 3, mixes the two. Examples passes each time, once with nothing to spare.
- **Everything around the help changed too.** The text is longer, and both sides of the change lie in the folder. The plain reader had not been tried like that; the control did it. The list and the examples share 3 faults. That may come from the new set-up, or these faults may simply be easier.
- **3 of the 5 are from one project**, pypdf.

What speaks for examples: all 20 readers ran code on both sides, and for the 5 faults their own runs showed the wrong behaviour they describe. `pypdf-6353efe` was named by no other reader.

## Why the list did not help

The readers judged all 314 lines. They called 23 "breaks something", 105 "intended and announced", 186 "no harm".
For 4 of the 20 faults the list held the fault or its direct cause. Two of them were named. In the other two the reader looked at the right line and waved it through:
in `fastmcp-b5c9b56` it called the new path check "intended and announced", which is true, and did not ask whom it shuts out.

## What we asked for next

The control above, before any larger test. It is done.

## Cost and problems of the first step

- **$12.14 of the $35**: readings $7.39, grading $2.36, pilot and texts $2.39.
- The program that makes the lists read the whole project for 12 of the 20 faults. For 8 it ran out of memory (14 GB) or time (45 minutes a side): 7 lists come from the part around the change, 1 from the changed files alone ([`lists/how-made.md`](lists/how-made.md)).
- Each entry of a list is cut at 700 characters. This cut 12 entries in 7 of the 20 lists. The reader was not told. None of them belongs to a fault whose cause the list showed, except `pypdf-a3061e3`, which was named.
- Graded twice: 4 changes, as planned. But 2 of these had no remarks, so only 6 remarks were judged twice, all the same. None of the named faults was among them.
- The check for experiments cannot pass. The other steps were not run, so there is no result for four of the six ways. And a line break in the plan made `fastmcp- edc991e` of `fastmcp-edc991e`; its two runs are called "not planned". We leave the plan as it is.

The one fresh judge found nothing that must be fixed: [`judge.md`](judge.md). Their smaller points are worked in above.

# The plan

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
