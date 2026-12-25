# Statement alarm: do statements warn about faults that a reader of the diff misses?

**State: the gate is open. A mid-size model that reads only the diff, the message and the project before the change misses half of the real faults.
Whether statements catch any of them is not measured yet.** Protocol: [`PROTOCOL.md`](PROTOCOL.md).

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
- **Grading:** a second grading of 10 cases gave the same verdict on every remark. I read the verdicts on all cases where the arms differ and on every case after the twentieth, and those on the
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
- Spent: 26.7 dollars on counted runs, 3.9 on the pilot.

## Next step

The second part of the protocol: statements for the touched functions, written from the code before the change by a writer who sees neither the change nor the repair. It has to be pushed before its first run,
with the gain it can detect and a fresh plain reading as the comparison, since a second reading alone would name some of the faults missed here. About 29 of the 60 dollars are left.

Environment variables: `READER_MODEL` (mid-size), `GRADER_MODEL` (larger), `MODEL_LOG` (a private file that records which model answered).

| Folder | Holds |
|---|---|
| `regressions/` | per project, every fix looked at, the tests it repaired, and the change that broke them |
| `cases.json`, `dropped.json` | the counted cases, and the ones dropped with the reason |
| `gate/` | every run, memory probe and grade |
| `pilot/` | 3 faulty and 3 harmless changes read before the protocol, never counted |
| `prompts/`, `scripts/`, `setup/` | what is sent, what is run, and how the projects are installed |
