# Protocol: do statements warn about changes that a reader of the diff misses?

Written before the first counted run. This part covers the gate only. If the gate opens, a second part is written and pushed before its first run.

## Question of the gate

How many real faults does a model miss that sees only the diff, the commit message and the project before the change? If it misses few, statements have nothing to add.
The answer holds for this reader with these limits (one mid-size model, one run, three remarks, no running of code), not for every reader.

## Faulty changes

- Projects: public Python projects with many merged changes since October 2026, listed in the README with those that yielded nothing.
- `scripts/find_regressions.py`: for every merged change since 1 October 2026 that touches source and tests, take the tests that fail just
  before it and pass after it. Run them on older commits. If they passed at one, bisect to the merged change that broke them. So every
  case is executed: the repair's test passed before the change, fails after it, and passes after the repair. No person or model chooses.
- `scripts/select_changes.py`: at most 400 changed source lines in at most 12 files, whole diff at most 60,000 characters, not a revert,
  and the test fails at the change with the same kind of error as just before the repair. Where the error differs I read the case and say what I did.
- `scripts/check_loud.py` runs the tests the project already had at the change. If one that ties the change to the repair fails there, the
  fault was loud, not silent, and the case is dropped.
- I read every case left and drop only those that are no fault of the change: it announces the very behaviour the test calls wrong; it only
  exposes an older fault; the change cannot reach the test, whose outcome varies from run to run; or the failure comes from my setup. Every drop is listed with its reason, before any counted run.
- Cases used in the pilot are out. If more than 40 are left, 40 are drawn with seed `alarm`, at most 8 per project. The search ended on 25 December at 05:20 UTC
  (first set to 23 December, 18:00; moved twice before any counted run: the allowance of model calls ended too early on that day, and then the
  machine stood still for 36 hours). If fewer had been found by then, all would be taken, the number is reported, and so is how rough the decision is.
- What this finds: silent faults in behaviour that a later test pins. It misses faults that were never repaired or repaired without a
  test, those in long test functions
  that already failed for another reason, and those whose test file cannot be loaded on the older commit. Most histories start in January 2026 (a second
  pass goes back further where time allows), so old faults are rare here: the first 18 pairs were repaired after about 19 days in the middle. Faults
  noticed fast are probably easier to see, so the miss rate is probably too low rather than too high. Easy cases are not dropped.

- A result of its own: the share of fixes with a test that repair a real regression, per project.

## Harmless changes

For each case one change of the same project, near in size and date and at least 20 days old, none of whose lines a later fix wrote over (rule in `select_changes.py`).
"Harmless" means only that nobody repaired it so far. 20 of them are drawn with seed `harmless` from the partners of the counted cases.

## Rivals

Both get the same prompt (`prompts/reader.md`), model (mid-size) and effort, read and search the project before the change, and
cannot run code or see any history. Each may make **at most 3 remarks**, the most certain first, and is told that a wrong one costs as much as a right one gains.

- `plain`: nothing more.
- `callers`: one sentence more (`prompts/arm-callers.md`): find the callers, write down what they rely on, check it against the code after the change.

One run per case and arm. No run is repeated unless the service failed; repeats are listed. A failed run or grade is kept apart and never counts
as a miss; a case is graded only when both arms have a valid run. The model that answered is checked for every run.

## Memory

All repairs are from October 2026 or later, but the reader's training may reach that far. A probe asks the same model, with only the commit
message, whether it *remembers* the repair, and wants evidence that is not in the message (`prompts/memory.md`). The gate uses all cases; cases it remembers rightly are named and the figure without them is given.

## Grading

A larger model, not told the arms, gets all remarks on a case shuffled. For faulty changes it also gets every repair tied to the change, the names
of the tests that tie it and how the first of them failed. Only the fault those tests show counts, not other things a repair mends. If several repairs are tied to one change, naming any one counts as found. The grader says for each remark which fault it names, if any (`prompts/grade.md`). For harmless changes it can read the project and says whether each remark is
true, true only for constructed use, announced, or false (`prompts/grade-harmless.md`). A second pass in another order covers 10 faulty cases. I read all verdicts on
faulty cases where the arms differ and 10 others, and report every one I disagree with; the count uses the grader's verdict.

## Measures

1. Share of faults named by each arm in its up to 3 remarks; also by its first remark alone.
2. The same per project, so that one project cannot carry the result unseen, and without the largest project.
3. Per harmless change and arm: remarks made, and how the grader judged them. Every remark there is one nobody has needed so far; the false ones are also wrong.
4. For every missed fault, whether a statement about a function the change touches or calls could have named the behaviour. I judge this by reading, after the counts.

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

With fewer than 40 faults the same share decides. With 25 it opens with 11, 49 and 85% chance at true miss rates of 20, 30 and 40%; the README gives the figures for the real number.

## Stop rules

- Stop at 60 dollars for the whole experiment, or 24 hours after the first counted run. The counted runs of the gate are expected to cost about 25 to 30 dollars.
- A larger model attacked this protocol before it was final; ten findings led to the changes seen in the history of this file.
- After the commit "Fix the protocol of the gate" no case, prompt, limit or measure changes. Later analysis is marked as such.
- After the pilot one rule of the reader's prompt changed: it told the reader not to name speed, but in a few cases (such as `pypdf-a3061e3`, `agents-6d1e385`) the fault is memory or data read.
  Now far more memory, time or data read counts as a broken behaviour. Trailers and addresses of people are taken out of the messages.
- Drawn on 25 December from 77 regressions among 2767 fixes: 62 cases by the rules, 3 used in the pilot, 9 dropped after reading, 50 left, 40 drawn.
- Pilot: 3 faulty and 3 harmless changes, both arms. The plain reader named 2 of the 3 faults, as did the other.
