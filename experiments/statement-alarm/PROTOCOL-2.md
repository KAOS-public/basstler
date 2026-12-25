# Protocol, second part: do statements catch the faults the plain reader missed?

Written and pushed before its first counted run. The gate's figures are known here: the plain reader missed 20 of 40 faults.

**This part cannot show faults that statements make a reader lose**, because it uses only faults the plain reader missed.

## Cases

- The 20 faults the plain reader missed in the gate (`second-cases.json`). They were chosen *because* it missed them, so any second reading looks good on them.
  **The only comparison that counts is a fresh plain reading of the same 20**, with the same model, prompt and number of remarks.
- For false alarms the first 6 harmless changes in the order drawn. Their plain readings from the gate are the comparison: these changes were not chosen by what a reader said.

## Statements

`scripts/write_statements.py`, one rule for all: the functions of the old code in which the change writes a line, most changed lines first, at most 5; a class or module only where the
change writes in no function. For each at most 5 statements. The writer (same mid-size model) gets the project before the change and the names of these functions (`prompts/write.md`). It is not told that there
is a change, a message, a repair or a fault. That a function is on its list is the only thing it learns from the change. I choose no function and edit no statement.

Each statement comes with a check where the writer can give one: a file with one pytest function. A program runs it on the old code:

- **checked**: the check passes twice on the old code, if need be after one round in which the writer sees the failure and corrects the statement or the check, or withdraws it (`prompts/mend.md`).
- **only read**: no check, or none that passes.
- **stops holding**: a checked statement whose check fails twice on the code after the change. Apart from this I count those that fail only because a name or a parameter is gone.

First figures to report: how many statements there are, how many have a check, how many were wrong at first by that check.
**Truth:** 30 of the statements left, drawn with seed `truth`, are read against the old code by me: true, false or unclear, and whether the statement only repeats the function's own expression. A false one is counted even if its check passes.

## Arms

| Arm | Sees |
|---|---|
| `plain` | diff, message, project before the change: the gate's prompt, run anew |
| `text` | the same, and all statements left, as text, without a word on which were checked |
| `list` | the same, and only the statements that stop holding, with what the failed test said. Where none does, its prompt would be the plain one, so the fresh plain result counts for it |
| `program` | no reader: the statements that stop holding are the remarks. Counted once with all of them and once with the first three written |

`text` has had a program's help too: the round of corrections. So it shows text at its best, not text nobody ever checked.
`list` and `program` against `text` shows whether an explicit check adds anything over text.

What the project's own tests and a type checker (mypy, errors that are new after the change, in the files changed) say about the 20 faults is reported next to these. For the tests it is known:
a fault was dropped if a test that ties it to the repair failed at the change.

## Grading

As in the gate, with the same prompts and larger model: all remarks on a case shuffled, arms not told. The remarks of `program` can be recognised by their form.

## Measures

1. **Faults that only statements catch**: named by `text`, `list` or `program` and not by the fresh plain reading. The three ways together have three tries against one, so each way is also given alone.
2. For each way against the fresh plain reading: faults gained and faults lost, and the one-sided sign test on these.
3. `list` and `program` against `text`, the same way.
4. False alarms on the 6 harmless changes: remarks per change and how they were judged; for `program` the number of statements that stop holding.

**Smallest gain 20 cases can show:** 5 faults gained and none lost, or 7 gained and 1 lost (one-sided 5%). In the gate the reader told about callers named 2 of these 20, so the fresh plain
reading should name about 10%. The chance to show a gain is then:

| True share named with statements | 20% | 30% | 40% | 50% | 60% |
|---|---|---|---|---|---|
| Plain names 10% | 9% | 29% | 56% | 80% | 93% |
| Plain names 20% | 2% | 9% | 25% | 49% | 74% |

So only a large gain can show. A smaller difference is reported as "cannot tell". On 6 harmless changes nothing but a flood of false alarms can show.

## Forecasts, made before the runs

- By my reading after the gate, a plain statement about a touched or called function could have named about 8 of the 18 faults that both readers missed: `narwhals-7dc193c`, `fastmcp-edc991e`, `fastmcp-b5c9b56`,
  `agents-d33794a`, `fastmcp-9f5d434`, `nicegui-0aaceaf`, `agents-28d9e74`, `django-537c6df`. Perhaps 6 more: `pypdf-6353efe`, `agents-2e66aa0`, `fastmcp-21dc2a0`, `agents-6d1e385`, `mypy-b645e06`, `nicegui-cb94767`.
  Hardly: `pypdf-a3061e3`, `scrapy-a0e3b34`, `agents-2097fa5`, `sqlalchemy-6793728`.
- That was with the repair known. A writer who does not know it will hit fewer: I expect of 20 `plain` 2, `text` 4, `list` 4, `program` 3, and 80% of the statements checked.

## Money and stop rules

- 60 dollars in all, of which 31.7 are spent (30.7 for the gate and its pilot, about 1 for a pilot of the writer on two pilot cases, one run of it lost to a time limit).
- After the statements are written, before any reader runs, the rest is reckoned with 0.22 dollars a reading and 0.20 a grading. If that goes beyond 59, the arm `list` is dropped, not cases.
- What is left at the end goes to faults the plain reader *found*, in the order drawn in `second-cases.json`: statements, `text` and a fresh plain reading. This alone can hint at losses.
- One judge (mid-size model, medium effort) afterwards, and one round of repairs. Its cost, and that of the session that runs all this, is not in these sums.
- A failed run is repeated and listed, never counted as a miss.
- After the commit "Fix the second part of the protocol" no case, prompt, limit or measure changes.

Pilot of the writer (`pilot/statements/`): 36 statements on two pilot cases, all with a check that passed at once; 16 stopped holding, 15 of them because the change removed one method.
