# Flows from tests: what an independent judge found

The judge did not build the experiment. It read the tool at `4bf018df9`, counted the four aims again, ran the
command on five pull requests and read nine pages next to their diffs, on 23 December 2026.

**Verdict: drop the page, and skip the extra round the report proposes.** The tool is accurate and honestly
reported. But its one shown benefit is naming callers that are not in the diff, and a search of the code gives
that too.

| Claim | Judge |
| --- | --- |
| Aims before building, tool frozen, deviations stated | Holds. The questions and the answers are in one commit, so their order cannot be shown. |
| Aim 1: 19 of 24 reached | Holds. In 12 pull requests one flow only shows changes that run while modules load. |
| Aim 2: true steps, but 56 of them | Holds. The check left out the marks: of 51 steps marked "removed", 20 are still called, one level deeper. |
| Aim 3: +10 points | The sum holds, but it is weaker than stated, see below. |
| Aim 4: same page twice, about 2 minutes | Holds. Only small changes were repeated. |

## Why +10 points is weak

- Both readers of a group always agreed, so there are 60 results, not 120.
- The whole gain is 6 questions in 4 pull requests. Without #528 it is 5.5 points. Counted by pull request, chance
  alone gives as much in about 6% of tries, not in 0.25%.
- The kinds of question match what the page lists. None asks what the change does or whether it has a bug.
- The readers could not open the repository; a real reviewer can.

## On real pull requests

- #613 and #630, both newer than the sample, are right. **#627 misleads:** it changes how credentials are
  hidden, but the page opens with "reports the installed version" and lists the changed file under "other
  files", because the tool does not see code outside functions.
- In the judge's opinion 2 of 9 pages clearly help (#528, #544), 2 help in part (#532, #554) and 5 add little. A list
  of 56 steps is not readable.
- Leaving out what runs while modules load gives a middle page of 39 steps, but large pull requests still show 60 to
  110.

## Simpler ways

- At most five of the pull request's **own new or changed tests** reach 64 of 74 changed functions in 7 pull
  requests, where the tool reaches 72.
- A list of who calls each changed function, without running any test: about 500 lines by the judge's estimate,
  instead of 3,509.

**Not checked:** human readers, whole test suites, repeats on large pull requests, the marks of the other ten.
