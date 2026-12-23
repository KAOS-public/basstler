# Protocol: do statements warn about changes that a reader of the diff misses?

Written before the first counted run. This part covers the gate only. If the gate opens, a second part is written and pushed before its first run.

## Question of the gate

How many real faults does a model miss that sees only the diff, the commit message and the project before the change? If it misses few, statements have nothing to add.

## Faulty changes

- Projects: public Python projects with many merged changes since October 2026, listed in the README with those that yielded nothing.
- `scripts/find_regressions.py`: for every merged change since 1 October 2026 that touches source and tests, take the tests that fail just
  before it and pass after it. Run them on older commits. If they passed at one, bisect to the merged change that broke them. So every
  case is executed: the repair's test passed before the change, fails after it, and passes after the repair. No person or model chooses.
- `scripts/select_changes.py`: at most 400 changed source lines in at most 12 files, whole diff at most 60,000 characters, not a revert,
  and the test fails at the change with the same message as just before the repair.
- I read every case left and drop only those that are no fault: the change announces the very behaviour the test calls wrong, or the
  failure comes from my setup (a newer library, a test that needs a file of a later commit). Every drop is listed with its reason, before any counted run.
- Cases used in the pilot are out. If more than 40 are left, 40 are drawn with seed `alarm`, at most 8 per project. The search ends at about 18:00 UTC on 23 December. If fewer are
  found by then, all are taken, the number is reported, and so is how rough the decision is.
- What this finds: silent faults in behaviour that a later test pins. It misses faults that were never repaired or repaired without a
  test, and those in long test functions that already failed for another reason. Easy cases are not dropped.

- A result of its own: the share of fixes with a test that repair a real regression, per project.

## Harmless changes

For each case one change of the same project, near in size and date, none of whose lines a later fix wrote over (rule in `select_changes.py`).
"Harmless" means only that nobody repaired it so far. 20 of them are drawn with seed `harmless` from the partners of the counted cases.

## Rivals

Both get the same prompt (`prompts/reader.md`), model (mid-size) and effort, read and search the project before the change, and
cannot run code or see any history. Each may make **at most 3 remarks**, the most certain first, and is told that a wrong one costs as much as a right one gains.

- `plain`: nothing more.
- `callers`: one sentence more (`prompts/arm-callers.md`): find the callers, write down what they rely on, check it against the code after the change.

One run per case and arm. No run is repeated unless the service failed; repeats are listed.

## Memory

The model could know the later repair. All repairs are from October 2026 or later. A probe asks the same model, without project or diff, which
fault was later found in this change (`prompts/memory.md`); the same grader marks it. Results are given with and without the cases the probe names.

## Grading

A larger model, not told the arms, gets all remarks on a case shuffled. For faulty changes it also gets the repair and its failing
test, and says for each remark whether it names the repaired fault (`prompts/grade.md`). For harmless changes it can read the project and says whether each remark is
true, true but announced, or false (`prompts/grade-harmless.md`). A second pass in another order covers 10 faulty cases. I read all verdicts on
faulty cases where the arms differ and 10 others, and report every one I disagree with; the count uses the grader's verdict.

## Measures

1. Share of faults named by each arm in its up to 3 remarks; also by its first remark alone.
2. The same per project, so that one project cannot carry the result unseen, and without the largest project.
3. Per harmless change and arm: remarks made, and remarks judged false or announced. A true remark on a harmless change is counted apart: it is right, but nobody needed it.

## Gate

**Go on only if the better arm (the one that names more faults) misses at least 30% of the faults.** The point estimate decides.
The 95% interval is about 14 points to each side with 40 faults.

**Early stop.** The cases are put in a random order (seed `alarm`). The first 20 are run and graded first. If the better arm misses at most 2 of
them, the gate closes there and nothing more is run on faults. Otherwise the rest follows.

| True miss rate | Closes after 20 | Gate opens in the end (40 faults) |
|---|---|---|
| 10% | 68% | under 1% |
| 20% | 21% | 9% |
| 30% | 4% | 56% |
| 40% | under 1% | 93% |

So the early stop wrongly closes a gate that should open in at most 4 of 100 cases. These figures are for one arm; taking the better of two makes opening a little less likely.

## Stop rules

- Stop at 60 dollars for the whole experiment, or on 24 December 2026 at 22:00 UTC. The counted runs of the gate are expected to cost about 25 to 30 dollars.
- After this commit no case, prompt, limit or measure changes. Later analysis is marked as such.
