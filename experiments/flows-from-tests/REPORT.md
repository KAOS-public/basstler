# Flows from tests: report

An independent judge says to drop it instead of trying another round: see [JUDGE.md](JUDGE.md).

## The problem

A diff lists changed functions by file. A reviewer wants to start from what the program does:
which command runs, which steps it takes, and which of them this pull request changed. A flow
written by hand is work, and after a while it no longer agrees with the code.

## The idea

Nobody writes a flow. The tests that already exist run the program, so the flow is read from
them. For a pull request, the tool picks at most five tests that run changed functions,
preferring those that start highest up in the program. It runs them before and after the
change, records every call, and draws one *flow* for each: an indented list of steps, where a
*step* is one call, named from the function's name and docstring. Changed steps are marked as
added, removed, changed inside, or called in another order, and each opens its own small piece
of the diff. Parts without a change are *folded*, which means hidden behind one line. Changed
functions that no flow reaches are listed. No language model takes part.

## Try it

```sh
uv run basstler flows c6cea071^1 c6cea071 --output flows
```

This takes about two minutes and writes `flows/flows.html` and `flows/flows.json` for #528.

## What was measured

The tool was tuned on #498 to #520 and then frozen. It saw #521 to #560 for the first time when
it was measured. #523 is left out, because it changes 813 files mechanically. 25 of the others
change Python functions. The aims were fixed before anything was built (`PROTOCOL.md`).

| Aim | Result | |
| --- | --- | --- |
| 1. Five flows reach 80% of the changed functions that tests run, for at least 70% of pull requests | 19 of 24, **79%** (95% range 60 to 91%) | **met** |
| 2. The median page shows at most 40 steps, and 36 steps drawn at random are all true | **56 steps**; 36 of 36 true | **refuted**, by its size |
| 3. Readers with the page give at least 15 points more right answers than readers with the diff only | 97% against 87%, **+10 points** (95% range 2 to 22) | **refuted** |
| 4. The same page twice, and under 5 minutes for the median pull request | the same bytes for 6 of 6 pull requests tried; **1 min 57 s**, slowest 4 min 11 s | **met** |

- **Aim 1.** #527, #530, #541, #551 and #552 fail. #547 is not counted, because no test runs
  what it changes. The 95% range goes below 70%, so another set of pull requests could miss the
  aim. Between 15 and 26 of the 295 changed functions (5 to 9%) are run by no test at all; why
  this is not one number is said below.
- **Aim 2.** 30 of the 36 steps were checked by reading the code, and 6 with a second,
  separately written recorder. Two of the 25 pages are empty; without them the median is 63.
- **Aim 3.** 12 pull requests, 60 questions, 120 answers in each group. The gain is probably
  real: mixing the groups at random gives one as large in 0.25% of tries. But it is smaller
  than the aim, and uneven: +60 points on #528, +20 on three others, none on the other eight.
  Readers with the diff only were already right 87% of the time, so at most 13 points could be
  gained: these questions could not have shown 15. The page helped most on "what else reaches
  this?" (+25) and not at all on "what starts this?".

The ways not kept, on the same pull requests:

| Picking tests | Folding | Aim 1 | Median steps |
| --- | --- | --- | --- |
| **highest start first** | **calls on the way, and the ones beside them** | 19 of 24 | 56 |
| highest start first | only the calls on the way to a change | 19 of 24 | 45 |
| most changed functions first | calls on the way, and the ones beside them | 19 or 20 of 24 | 45 |
| most changed functions first | only the calls on the way to a change | 19 or 20 of 24 | 34 |

The last way would have met the size aim. That is known only after looking, so it is a lead
and not a result.

## What was not measured

- **All tests of every pull request.** To learn what *any* test runs, the whole test suites were
  run for 5 pull requests: #527 and the four whose result was in doubt (#530, #547, #551,
  #552). They were stopped before eight more that still have functions to look for (#529, #533,
  #534, #536, #541, #542, #553, #554). Aim 1 is 19 of 24 whatever those would show.
- **The second run** was made for 6 pull requests (#522, #525, #528, #538, #539, #549), where the
  plan asked for at least 5. It was stopped before #534 and #553.
- **People.** The readers were language model agents, not human reviewers, and they got the page
  as text.

## What it does not do

- It sees only what tests do. A flow is a test's way in, which is not always a user's.
- It tries all tests of the changed packages, but only a sample of the packages that use them.
  So it says "no test tried reaches this" about functions that another test does run. This is
  why #530 has an empty page.
- Large pull requests give long pages: up to 127 steps.
- Much of the length is code that runs while Python loads modules. Leaving that out would bring
  the median to about 40 steps. This too was seen only afterwards.
- Step names are only as good as the docstrings, and long ones are cut.
- It says that a step changed, not whether its result did.
- It runs the pull request's code and tests, so use it only on code you trust.

## Recommendation: go on, do not land yet

The steps are true, the page is quick to make, and nobody has to maintain it. But it is too
long, and it helps readers less than hoped. Do one more round before landing:

1. fold what runs while modules load, and pick the tests with the most changed functions first;
2. try the tests of the other packages that name a changed function, not a fixed sample;
3. measure again on pull requests merged after #560, with harder questions.

If that round meets the aims, split it into these pull requests:

1. the recorder of a test's calls;
2. the list of changed functions between two commits;
3. picking the tests and running them on both sides;
4. comparing the two call trees, and folding;
5. the page, the JSON document and the command.

## Checking the numbers

`record_pull_requests.py` records the pull requests, `record_whole_suites.py` finds what any
test runs, and `measure.py` prints aims 1, 2 and 4. The records are too big to keep here
(606 MB); `results/` holds what was read from them, the pages as JSON, the 36 steps and
`measured.txt`, the output of `measure.py`.
`reader-test/` holds the questions, answers and marks, and `reader_test.py score` scores them.
