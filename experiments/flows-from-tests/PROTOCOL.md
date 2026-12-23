# Flows from tests: protocol

Written and pushed before anything was built. The numbers below never change; anything
done differently is listed under *Deviations* at the end.

## Problem

A diff lists changed functions by file. A reviewer wants to start from what the program
does: which command runs, which steps it takes, and which of those steps the pull request
changed. Writing such flows by hand is work nobody keeps up, and a written flow can
disagree with the code.

## Idea and hypothesis

Write no flow: take it from tests that already exist. A test that enters through a command
or a public class already runs a whole flow. For a pull request, a few tests are chosen that
together run the most changed functions and enter highest up. They are run on the base and
on the head while calls are recorded, and one call tree is drawn per flow, with the changed
steps marked. No language model decides anything.

**Hypothesis:** a handful of existing tests reach most of the tested changed functions, the
page stays small, it is true to the code, and a reader who has it understands more than a
reader who has the diff alone.

## Words

- **Changed function:** a function or method in `packages/*/src` whose code differs between
  base and head, or exists on one side only. Documentation strings, comments and layout do
  not count. Nested functions count with the function around them.
- **Reached:** the function's body started at least once while a test ran, on the head, or on
  the base for a removed function. Child processes running the repository's Python count.
- **Function any test runs:** reached by at least one test of the whole recorded suites.
- **Flow:** the calls of one test, from the first call the test makes into `packages/*/src`.
- **Step:** one line of the drawn call tree. *Shown before anything is opened* means the
  page as it loads, all flows together, everything folded left folded.

## Sample

- Look and tune only on the pull requests merged as #498 to #520.
- Report on #521 to #560. The tool sees them for the first time when measured. #523 touches
  813 files mechanically and is left out.
- Base is the merge commit's first parent, head the merge commit.
- A pull request counts when it has at least one changed function as defined above. For
  measure 1 it also needs one that a test runs; those without are named, not counted.

## What is compared, and how the choice is made

On #498 to #520 only:

- **Choosing tests:** *coverage first* (each time the test that adds most changed functions,
  the higher entry point breaking ties) against *entry first* (each time the test with the
  highest entry point that adds any changed function, coverage breaking ties). The one with
  more pull requests meeting measure 1 is kept; on a tie the one with the higher entries.
- **Folding:** *path only* (the calls that lead to a changed step) against *path and
  neighbours* (also the calls just before and after each step on that path). The one that
  shows more is kept if its median page has at most 40 steps, otherwise the other.

Both losers are also reported on the held-out pull requests, as information only.

## Success numbers

1. **Reach.** For at least 70% of the counted held-out pull requests, at most 5 flows reach at
   least 80% of the changed functions that any test runs. The share of changed functions no
   test runs is reported beside it.
2. **Small and true.** The median held-out page shows at most 40 steps before anything is
   opened, *and* every one of at least 30 steps drawn at random with a seed is really called
   there, in that order, when checked against the code by hand.
3. **Understanding.** On at least 10 held-out pull requests, fresh agents that see neither this
   text nor an opinion answer the same questions, one group with the diff only, one with the
   diff and the flow page. Each reader sees a pull request once. The group with the page has at
   least 15 percentage points more right answers.
4. **Same twice, and quick.** The same input gives the same page twice, byte for byte, for every
   held-out pull request it is tried on (at least 5), *and* the median pull request takes under
   5 minutes on 4 cores, everything included.

**Refuted** when any of these fails; each is reported on its own as met or refuted. An error
found in one of the 30 steps refutes measure 2, even if the tool is mended afterwards. A page
that cannot be built counts as a failure, not as a missing value.

## How measure 3 is run

- Pull requests: 12, drawn with seed 20261223 from the counted held-out ones for which some test
  runs a changed function.
- Questions: 5 for each, written by a fresh agent with the code of base and head and the diff,
  before any page is shown to anyone. It is not told what the page looks like. The questions
  ask what starts this, what happens just before and just after the changed step, and what else
  reaches it. Each has a short answer that the code settles.
- Readers: two for each pull request and group, so 12 x 5 x 2 = 120 answers a group. Both
  groups get the same instructions and the same diff; one also gets the page's text.
  They may not open the repository.
- Marking: a fresh agent marks every answer right or wrong against the key, in shuffled order,
  without being told the group.
- Range: 95% interval of the difference, from 10,000 draws of whole pull requests with
  replacement; and how often shuffling the groups within each pull request gives a difference at
  least as large.

## Deviations

- **Which pull requests the readers could get (measure 3).** The 12 were drawn from the 23
  whose changed functions the tool's own survey reached, because the whole suites had not run
  yet. They later showed that #530 also counts, so the pool should have been 24.
- **Steps not settled by reading (measure 2).** Of the 36 steps, 30 were settled by reading the
  code. The other 6 hang on what a library or a handed-over function calls, so they were
  settled by running the test under a second, separately written tracer (`second_tracer.py`).
- **Whole suites on #498 to #520.** They were not run, so the choice made there compares with
  what the survey found (`TUNING.md` says why this cannot change the choice).
- **What the readers with the page saw.** They got the page as text, with the small diffs of
  its changed steps opened and every fold left folded.
- **Order of the whole suites.** On the held-out pull requests they ran first for #530, #547,
  #551 and #552, the ones whose result could still change, then for the rest. They were stopped
  after #528 for lack of time; the share of functions no test runs is therefore a range.
