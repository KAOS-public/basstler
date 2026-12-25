# How the test is done

Fixed with `plan.yaml`. A later change goes into `log.yaml`.

## Cases

70 changes of 18 open projects, listed in `plan.yaml`.

- **20 missed**: real faults the plain reader did not name last time.
- **20 found**: real faults it named. They show whether a way loses faults.
- **10 new**: every other checked fault of the last search that no reader has seen. No lot is needed: all are taken.
- **20 harmless**: changes with no known later repair, from the last test.

Each fault has a repair and a test that passes before the change, fails after it and passes after the repair.
Results are also told for each of the three groups of faults and for each project, because fastmcp has 15 of the 50 faults.

The pilot uses six others: django-0804aed, django-4bbc27c, django-3af5cb1, django-5c13b5a, mypy-902ebb2 and mypy-5f39053.
Before the gate the model is asked, without the change's code, whether it remembers a fault of the ten new changes, as was done for the others. A remembered one is told apart in the results.

## The reader

The same model at medium effort for all ways, the same basic text, the old and the new project in the folder, at most 3 remarks.
The folder holds no git history, no repair, no other case. Before the first run a script looks for any later copy of the project inside the environments.
Only `examples` may run code. The others may read and search.

**Money.** Each run gets $0.45. A further plain reading starts only if at least $0.17, the price of a usual one, is left for it and $0.05 for the joining call.
So a way whose own reading costs more gets fewer plain readings, and `plain-several` gets the most.
The joining call sees only the remarks, without which reading wrote them, and gives back at most 3. It has the same text for every way.
A single call stops at its share of the money. A run stopped without an answer counts as having no remarks.

**`effects`.** The list comes from `free-look/effects/` (whole project; if that breaks, needs more than 14 GB or 45 minutes, the part around the change; then the changed files alone).
It shows only functions the change writes in. The reader must answer each line with *intended and announced*, *no harm* or *breaks something*, and say why in one sentence.
If the list is empty the reader gets the plain text; the run still counts for `effects`.

**`examples`.** The reader gets one command that runs a Python file or a test against the old or the new project, in the box of `scripts/closed_box.sh`: no network, nothing writable but its own folder, 60 seconds, and nothing to see of the machine's other folders, where the repairs lie.
It is asked to try at least three inputs on both sides before it answers.

## Nobody steers by the repairs

The one who wrote this plan knows the repairs. Therefore:

- A fresh helper writes the texts for the readers and the joining call. It gets this file and the six pilot changes, and neither the cases, nor the free look, nor the last results.
- The texts may change only during the pilot, on these six changes, which are not among the 70. They are pushed before the gate.
- The form of the effects list is fixed at this commit. (It was shaped while its writer looked at about seven of the 40 changes; the gain it brings may be a little too good there. The 10 new faults show this.)
- A second fresh helper grades. For one case and repeat it sees all remarks of all ways, mixed, without the way, together with the repair. Readers are told not to say how they know something.
- Every fifth case is graded twice by helpers that do not know of each other. If they disagree on more than one remark in ten, all are graded twice and a third decides.
- The planner reads no single verdict before the counts are pushed.

## Steps

| Step | What | Expected cost | At most |
|---|---|--:|--:|
| 0 | Pilot on 6 other changes: texts, box, prices | $8 | $10 |
| 1 | **Gate**: `effects-alone`, `examples-alone`, 20 missed faults, once | $19 | $25 |
| 2 | First repeat, 50 faults, `plain-several` and the ways left (`plain` is its first reading) | $80 | $85 |
| 3 | 20 harmless changes, the same ways | $32 | $35 |
| 4 | Second repeat, 50 faults, the ways left | $80 | $85 |
| | **All** | **$219** | **$230** |

- No way passes the gate: the test ends at about $27. This is a result.
- One way passes: about $165.
- No way is ahead after the first repeat: it ends at about $107.
- The steps' limits add up to more than $230; the $230 is the hard stop.

Prices are those of the last test: a reading $0.17 (one in ten above $0.32), a grading of one case $0.16 to $0.19, here more because it holds more remarks ($0.25 to $0.30).

## Why the gate asks for 4 of 20

The plain reader named 2 of these 20 when asked again. A way that brings nothing passes with a chance of 13%.
A way that names 10% more of all faults passes with 92%, one that names 15% more with 99%.
Gate runs are never added to the main numbers. These 20 faults were picked because the plain reader failed on them, so any second reading looks better on them than it is; only the 50 faults, where `plain-several` reads again too, tell whether a way helps.

## What is counted

1. Main: faults named, each way against `plain-several`, over the 50 faults, mean of the repeats made.
2. Faults that `plain-several` names and the way does not.
3. On harmless changes: remarks, and how many are false, shown by running where possible.
4. For `effects`: how the list was made, how often it was empty, and the gain on faults with and without a list.
5. For `examples`: how many runs really ran something on both sides, and on how many cases it could not.
6. Money, seconds and memory of each way, with the time to make lists and environments apart.

## What is approved, and what was fixed before the first paid call

- **Only steps 0 and 1 are approved, for at most $35.** `scripts/money.py` books every call in `money.jsonl` and refuses one that could go above. The other steps need a new decision; without it their runs are left out in `log.yaml`.
- The pilot must show that a reader can run code in the box. If it cannot, the test stops there.
- The reader and its effort are those of the last test (mid-size, medium). The larger model grades and writes the texts, as last time.
- In the gate a way's one reading gets $0.40, the money of a run without the $0.05 for the joining call.
- Each remark also has a private line *because*, for the record. The grader never sees it.
- Graded twice: the first of every five faults in the order of `missed.json`. The first grading counts, unless the two differ on more than one remark in ten.
- A call that fails for an outside reason is made again; the failed one is kept in `runs-failed/`, outside the count. A call stopped by its money is not made again.
- `scripts/check_cases.py`: on all 20 faults and the six pilot changes the box imports the project on both sides, and no environment holds a second copy of the changed files.
