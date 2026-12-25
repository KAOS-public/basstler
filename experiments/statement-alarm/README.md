# Statement alarm: do statements warn about faults that a reader of the diff misses?

**Result: not in this form. Of 20 real faults that a plain reader of the diff had missed, none was caught only through statements about the touched functions. This part cannot show faults that
statements make a reader lose, because it uses only faults the plain reader missed.**

**State: both parts are done.** Protocols, each pushed before its first counted run: [`PROTOCOL.md`](PROTOCOL.md) (the gate: does a plain reader miss enough?), [`PROTOCOL-2.md`](PROTOCOL-2.md) (do statements help?).

## Result of the second part

A writer saw the project before the change and the names of the touched functions, nothing about a change. It wrote 328 statements for the 20 faults, each with a check that a program ran before and after the change.

| Of the 20 faults missed before | Names the fault | Only this way, not by the fresh plain reading |
|---|---|---|
| Plain reader, run anew | 2 (forecast 2) | |
| Reader with all statements as text | 1 (forecast 4) | 0 |
| Program alone: statements that stop holding | 0 (forecast 3) | 0 |

- The reader's text had a program's help: statements whose check failed were corrected once before the reader saw them.
- **How sure:** none of 20 means that statements like these add at most about 16% of the missed faults (95% interval 0 to 16). This holds for one writer and one reader with one run each. A gain of 5 was needed to show one, and a moderate gain would likely have gone unseen (29% chance to see 30% against 10%); the sign test shows none. The one fault that
  only the plain reader named (`agents-2097fa5`) shows nothing.
- **Harmless changes** (6): the program raised 8 statements that stop holding, all announced by the change itself. The reader with statements made 6 remarks (3 true, 1 constructed, 2 false), the plain reader 3
  (1 true, 2 constructed). Too few to compare.
- **Faults the plain reader had found** (4, for the money left): the plain reader and the reader with statements both name 4 of 4 again, the program 1. No loss seen, but 4 cases would hide even a large one.
- **Does an explicit check add anything over text?** No sign of it: 0 against 1. A reader given only the statements that stop holding was not tested; that arm was dropped for its cost before any reader ran
  ([`second/MONEY.md`](second/MONEY.md)).
- **The project's tests and a type checker:** the tests that show the fault did not exist or passed at the time, else the case was dropped. mypy reports one new error in the 20 changes, a name
  defined twice in `fastmcp-9f5d434`, which is not the fault.

### Why the statements did not help

- **They could be checked, and in a sample they were true.** 444 of all 448 statements (26 changes and the 4 found ones) have a check that passes on the old code; the other 4 need a library that was not installed. 437 passed at once.
  7 failed for another reason: 5 checks were wrong, 2 statements were. I read 30 of the 391 drawn by lot against the old code: 30 true, 5 of them only repeat what the function's expression says. The judge read 10 of the 30 again and agrees.
- **They seldom said what breaks.** Two of the 328 statements say the behaviour the fault breaks: `django-537c6df`, and `agents-b62fc86`, which the plain reader names without any statement. In 4 cases one comes near
  ([`second/coverage.json`](second/coverage.json)). The writer often touched the right theme (a linked skill folder, class defaults, a body in a file) but not the case that breaks. The checks of both fitting
  statements tried other examples than the one that breaks.
- **They were often about other functions.** In 8 of the 20 cases the repair edits none of the functions described: `pypdf-6353efe`, `pypdf-8cd1b79`, `pypdf-a3061e3`, `fastmcp-edc991e`, `fastmcp-9f5d434`,
  `nicegui-0aaceaf`, `sqlalchemy-6793728`, `mypy-b645e06`. In the last one, and for part of `agents-2097fa5`, the limit of 5 functions cut off a function the repair edits.
- **The reader was not asked to go through them.** The prompt gave the statements as information. In `django-537c6df` a fitting statement was there and the reader did not use it.
- **What stops holding was not the fault.** 33 of the 328 stop holding, in 12 of 20 cases, 8 only because a name is gone. None is graded as naming the fault. Whether all were intended was not checked.
- After the gate I had guessed, knowing the repairs, that a statement could name about 8 of 18 faults. The writer, who did not know them, wrote almost none of these. Whether such a statement would have
  helped the reader was not tested.

**What this does not test:** statements written by the people who own the code, statements collected over time from past faults, more than 5 a function, functions called by the changed ones, or a writer that sees the change.

**Close calls.** `django-537c6df`: the plain reader and the reader with statements both name a neighbouring fault that the repair's message also mentions. Counted, it would be 3 against 2, and still nothing caught only
through statements. The grader calls one remark of the program there close too; the same holds for it. I read every verdict on the 20 faults and would change none. Remarks on these: 26 plain, 25 with statements, 33 by the program.

**Per project** (plain, with statements, program, cases): agents 2, 1, 0 of 6; fastmcp 0 of 4; pypdf 0 of 3; nicegui 0 of 2; django, mypy, narwhals, scrapy, sqlalchemy 0 of 1 each.

## Result of the gate

40 changes that broke something a later fix repaired, from 16 public projects, each shown by a test that passes before the change, fails after it and passes after the repair.

| | Plain reader | Reader told to look at the callers |
|---|---|---|
| Faults named, at most 3 remarks | 20 of 40 | 19 of 40 |
| **Missed** | **50%** (95% interval 35 to 65) | 52% (37 to 67) |
| Named by the first remark alone | 17 | 15 |
| Without the project with most cases (fastmcp) | 16 of 32 | 16 of 32 |
| Remarks made on the 40 faulty changes | 64, of which 22 name a fault | 69, of which 21 name one |

- The gate asked for at least 30% missed. Together the two readers name 22; 18 faults are named by neither. The added sentence did not help.
- **First 20 against last 20.** After the first 20 the better arm had missed 60%, in the last 20 the better one missed 35%. The order was random, so this is chance, and shows how rough 40 cases are.
- **Per project** (plain, callers, cases): agents 1, 1 of 7; astropy 1, 1 of 1; django 4, 4 of 5; fastmcp 4, 3 of 8; mypy 0, 0 of 1; narwhals 0, 0 of 1; nicegui 0, 0 of 2; optuna 1, 1 of 1;
  pylint 1, 1 of 1; pypdf 2, 2 of 5; pytest 2, 2 of 2; scrapy 0, 0 of 1; sqlalchemy 1, 1 of 2; sqlfluff 1, 1 of 1; sqlglot 1, 1 of 1; sympy 1, 1 of 1.
- **Harmless changes** (12 read, not the 20 planned: the 30 dollars for the gate were used up): the plain reader made 12 remarks, 6 true, 5 true only for constructed use, 1 false;
  the other 14, 8 true, 4 constructed, 2 false. So the readers are seldom wrong. They name something true that is not the fault.
- **Memory:** asked about each of the 40, the reader remembered no repair.
- **Grading:** a second grading of 10 cases gave the same verdict on every remark; 2 of the 10 (`agents-2097fa5`, `agents-28d9e74`) had no remark, so this rests on 8. I read the verdicts on all cases where the arms differ and on every case after the twentieth, and those on the
  missed faults among the first 20. I would change none; two are close: `sqlalchemy-6793728` (a miss that comes near) and `fastmcp-771b626` (a hit that is generous).
- **Could a statement have named the 18 faults missed by both?** My reading of repair and remarks, made after the counts and checked by nobody: for about 8 a plain statement about a touched or called
  function would do ("folders linked from elsewhere are found", "a failed entry leaves no listener behind"), for about 6 perhaps, for about 4 hardly (memory use, new accounting).

## How many fixes repair a regression

Of 2767 merged fixes and features with source and tests since October 2026, 1900 had a test that fails before and passes after. For 77 of these (4%) that test passed on some older commit,
so the change repaired something that had worked. The rest repair what never worked, or add something new. The share is a lower bound: a test that cannot run on the older commit shows nothing.

| Project | Changes looked at | Tests ran | A test was repaired | It had passed before |
|---|---|---|---|---|
| agents | 186 | 186 | 148 | 9 |
| aiohttp | 58 | 43 | 37 | 0 |
| astropy | 98 | 98 | 63 | 1 |
| beets | 52 | 52 | 39 | 3 |
| django | 96 | 88 | 78 | 7 |
| fastmcp | 411 | 378 | 337 | 20 |
| hypothesis | 56 | 55 | 20 | 1 |
| icalendar | 42 | 42 | 29 | 1 |
| marimo | 88 | 82 | 58 | 0 |
| mypy | 65 | 52 | 41 | 4 |
| narwhals | 104 | 103 | 59 | 4 |
| networkx | 31 | 31 | 23 | 2 |
| nicegui | 118 | 81 | 57 | 2 |
| optuna | 18 | 17 | 7 | 1 |
| poetry | 18 | 16 | 13 | 0 |
| pydantic | 51 | 0 | 0 | 0 |
| pylint | 121 | 121 | 105 | 1 |
| pypdf | 273 | 273 | 221 | 6 |
| pytest | 62 | 62 | 50 | 3 |
| scrapy | 154 | 45 | 28 | 3 |
| sqlalchemy | 82 | 75 | 63 | 2 |
| sqlfluff | 122 | 117 | 80 | 2 |
| sqlglot | 186 | 186 | 184 | 3 |
| strawberry | 65 | 62 | 35 | 0 |
| sympy | 51 | 49 | 42 | 1 |
| xarray | 91 | 88 | 59 | 1 |
| zarr | 68 | 40 | 24 | 0 |

pydantic could not be installed. marimo, agents, fastmcp, nicegui, sqlglot, sympy and xarray were not searched to the end.

## What went otherwise than planned

- The search stood still for 36 hours, because the machine was paused; the protocol's end of the search was moved twice, before any counted run.
- The harmless changes stopped at 12 of 20, in the order drawn, for want of money.
- One statement writer's run failed twice because no check was left to run after the corrections; the script was mended and the same answers used. No reader or grader run had to be repeated.
- Spent: 30.7 dollars on the gate with its pilot, 1 on a pilot of the writer, 24.9 on the second part, together 56.6 of 60. Not in this: the session that ran it and the judge.

## Next step

None is planned here. Both where the statements come from and how they are used may have to change. The judge, a fresh mid-size model that recomputed the figures and would change no grade, gives for each way
(forecasts are guesses, of 20 such missed faults):

| Way | Limit now | Best version | Next improvement | Forecast with it |
|---|---|---|---|---|
| Plain reader | one run, 3 remarks, cannot run code | larger model, several runs, runs old and new code | let it try examples on both | 7 (4 to 10) |
| Reader with statements | unranked list, no duty to check it, a writer who does not see the change | statements that aim at the change, a verdict on each | ask "holds or broken" for every statement, outside the 3 remarks | 3 (1 to 6) |
| Program alone | only the situations the writer chose; also reports what the change intends | many examples run on old and new code, aimed by the diff, then a filter for what is intended | let the writer see the diff and ask what the message does not mention | 5 (2 to 9) |

Environment variables: `READER_MODEL` (mid-size), `GRADER_MODEL` (larger), `MODEL_LOG` (a private file that records which model answered).

| Folder | Holds |
|---|---|
| `regressions/` | per project, every fix looked at, the tests it repaired, and the change that broke them |
| `cases.json`, `dropped.json`, `second-cases.json` | the counted cases, the ones dropped with the reason, and the choice for the second part |
| `second/` | statements with their checks on both sides, runs, grades, type errors, my reading of truth and coverage |
| `gate/` | every run, memory probe and grade |
| `pilot/` | 3 faulty and 3 harmless changes read before the protocol, never counted |
| `prompts/`, `scripts/`, `setup/` | what is sent, what is run, and how the projects are installed |
