# What makes a reader name the fault it misses today?

**Result of the first step: a list of effects does not help enough (3 of 20). Letting the reader run its own examples passes our bar of 4 with 5 of 20 as graded, or 4 if our own grading rule is kept strictly. It is not shown that the gain comes from the examples. We do not advise the full test yet.**

Only the pilot and the first step of the plan were approved and run. The comparison for the same money (`plain-several`), the other 30 faults and the harmless changes were **not** run.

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

## Why we do not trust the 5 yet

- **It is little.** Against the plain reader asked again, examples wins 4 faults and loses 1. Luck alone does that well in about 1 of 5 cases.
- **2 of the 5 were named before without running code.** Last time a reader that was told to look at the callers named them.
- **One of the 5 is graded against our rule.** Only the fault shown by the named tests counts. In `sqlalchemy-6793728` both ways describe a `Sequence` as default. The repair's message mentions that case, its tests show another one. Last time such remarks were graded as near, now as named. The mirror case is the list's remark on `django-537c6df`: in the message, not in the tests, not counted.
  Kept strictly, the rule gives **examples 4, list 2**. Kept loosely, examples 5, list 4: both pass. The fixed count, 5 and 3, mixes the two. Examples passes each time, once with nothing to spare.
- **Everything around the help changed too.** The text is longer, and both sides of the change lie in the folder. The plain reader has not been tried like that. The list and the examples share 3 faults. That may come from the new set-up, or these faults may simply be easier.
- **3 of the 5 are from one project**, pypdf.

What speaks for examples: all 20 readers ran code on both sides, and for the 5 faults their own runs showed the wrong behaviour they describe. `pypdf-6353efe` was named by no other reader.

## Why the list did not help

The readers judged all 314 lines. They called 23 "breaks something", 105 "intended and announced", 186 "no harm".
For 4 of the 20 faults the list held the fault or its direct cause. Two of them were named. In the other two the reader looked at the right line and waved it through:
in `fastmcp-b5c9b56` it called the new path check "intended and announced", which is true, and did not ask whom it shuts out.

## What we would do next

**Give the plain reader the new text and both sides, on the same 20 faults, and grade its remarks mixed with the saved ones: about $6.** This is a rough screen, not a proof: one run of 20 cannot tell 3 from 5. If it names 4 or more, nothing is left that speaks for the examples, and we would stop. With 3 the matter stays open. With 0 to 2 a full test is worth asking for, but with more hard faults than this plan has.
The full test would cost about $130 more (240 runs at up to $0.45, and grading). If examples brings 3 more of 20 missed faults, that is about 7% of all faults, and the full test would see that in fewer than 1 of 3 tries.

## Cost and problems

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
