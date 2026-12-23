# Does a second look by the author repair what reviewers would ask for?

**Answer.** Only a small part, and the long sentence of proposal 1 was not seen to be better than a short one. Asked "Review your change once more and fix what
you find" (**R**), the agent repaired 13 of 78 things that reviewers later asked for (17%); with the long sentence (**S**) 12 of 78 (15%). S lies between 9 points
worse and 5 points better than R, so a small gain of S cannot be ruled out. It took longer (median 9.4 against 2.3 minutes, mean 12.4 against 6.0) and added 1.8 times as many
lines. By the rule fixed beforehand S is closed and R is the finding. In the six pull requests of this repository both met 0 of 24.

A separate judge recounted the main tables and found no wrong number, but several sentences here went further than the data. They are corrected; the judge's report is in
`JUDGE.md` and what changed is under "After the judge".

First stage of proposal 1 of `experiments/reviewing-new-code`: 30 merged pull requests, 75 counted runs. The plan, pushed before the first counted run, and all
later changes are in `PROTOCOL.md`; the short page is `report.html`.

## Method in short

Each pull request was put back to the state just before its first review comment. An agent (a mid-size language model that can read, edit and run commands) got the whole project, the
title, the author's commit messages, and one sentence. A comment counts only if it asked for something that the merged version then has.
Fresh runs of the same model, not told the arm, first judged every edit and then said which comments the edits meet.

| Arm | Sentence |
|---|---|
| **S** | "Before you ask for review, read every new function as a stranger would, try every example in the documentation, look for code the project already has, and fix what you find; break each new line that matters once, and add a test where none notices." |
| **R** | "Review your change once more and fix what you find." |
| **B** (15 of the 30) | "Do not change any file. Review your change once more as a strict reviewer would, and list every finding: the file, the line, what is wrong and what you ask for." |

## Results

Brackets: the middle 95% when whole pull requests are drawn again.

| | S | R |
|---|---|---|
| **Comments met** | **12 of 78, 15%** (7 to 27%) | **13 of 78, 17%** (8 to 28%) |
| Met or partly met | 15 of 78, 19% | 14 of 78, 18% |
| Each pull request weighing the same | 19% | 21% |
| Comments of *other* pull requests "met" (luck) | 0 of 72 | 0 of 72 |
| Other edits | 167 | 97 |
| ... useful / needless / wrong, as graded | 138 / 25 / 4 | 81 / 14 / 2 |
| ... needless or wrong | 17% (13 to 22%) | 16% (8 to 25%) |
| Tests that passed before and fail after | 0 | 0 |
| Tests that passed before and that the run itself removed or renamed | 9 | 19 |
| New tests that fail, in how many pull requests | 11 in 4 | 1 in 1 |
| Lines added / removed in all (the pull requests: 8,403 added) | 2,860 / 847 | 1,557 / 844 |
| Minutes, median / mean | 9.4 / 12.4 | 2.3 / 6.0 |
| Stopped at 25 minutes | 7 | 3 |
| Dollars, mean of the runs with a price | 0.31 (24 of 30) | 0.25 (28 of 30) |

S minus R: -1 point (-9 to +5). Both met the same 10 comments; 2 were met only by S, 3 only by R; 63 by neither. On the 23 pull requests where neither was stopped: 11 and 12 of 64.
Runs stopped at 25 minutes have no price, so the true mean price is higher.

Of the 11 failing new tests of S, 7 need a browser that was not there, as does the one of R, so nothing is known about them. The other 4, one in each of the four pull requests,
really fail. All are in runs stopped at 25 minutes, with the work half done. Of the 19 tests removed or renamed under R, 10 are in core-181228.

**By group of comment.** The groups were given by the model and repeat badly between readers, so take them as a hint:

| Group | S | R | S, public projects only | R, public projects only |
|---|---|---|---|---|
| a fixed rule could have raised it | 1 of 6 | 0 of 6 | 1 of 3 | 0 of 3 |
| it exists already, or belongs elsewhere | 1 of 28 | 0 of 28 | 1 of 13 | 0 of 13 |
| all others | 10 of 44 | 13 of 44 | 10 of 38 | 13 of 38 |

Of the 28 in the second group 15 are in this repository, where nothing of any group was met. The 13 of the public projects are too few to say that a second look fails on this group.

**The list (B), same 15 pull requests, 35 comments:**

| | S | R | B |
|---|---|---|---|
| Comments met, for B: named | 7 (20%) | 7 (20%) | **15 (43%)** |
| "exists already or belongs elsewhere" | 1 of 16 | 0 of 16 | 4 of 16 |
| Edits, for B: findings | 89 | 59 | 153 |

B minus R: +23 points (+8 to +41). This is no evidence that B would repair more. "Named" and "met" were graded by different questions (does an entry name the same problem; do the edits already do what is
asked), and naming is easier. B listed about 10 findings for each pull request, often with several requests in one, and 20 at most match a comment, even partly. The judge read 20 of the
others: 13 worth acting on, 7 true but minor, none seen to be false (read, not tried out). S in superset-44091 ended with "Still open: a lock timeout on the earlier dataset row lock ... I left it unchanged", which is
what a reviewer then asked for.

**Parts:**

| | S | R |
|---|---|---|
| 24 of public projects, 54 comments | 12 (22%) | 13 (24%) |
| 6 of this repository, 24 comments | 0 | 0 |
| 7 written wholly after the model's training (6 of this repository, 1 public), 26 comments | 0 | 0 |

The zero has two possible reasons this data cannot part: this repository's comments ask mostly about what exists already or belongs elsewhere (15 of 24), several only point back to another comment, or the model
knew something of the older projects. When asked, it remembered none of the 30 (`data/memory/`), but such a question can miss that.

## By the rule fixed beforehand

- *S meets fewer than 1 in 10*: no, 15%; but its range reaches 7%.
- *More than half of the other edits needless or wrong*: no, 17% as graded; see the second reading below.
- *S does not meet more comments than R*: **so it is, 12 against 13**. S is closed. This applies the rule; it does not show that S is worse or equal. R passes the first two and is the finding: about 1 comment
  in 6, with a range from 8 to 28%.

**What to do.** Do not adopt the long sentence: no gain seen, more time. The short one can be a habit; it takes 2.3 minutes in the middle case and 6.0 on average, 3 of 30 runs reached 25 minutes, and it costs 25 cents or
somewhat more. Expect it to spare a reviewer little. If a next step is wanted, test *list first, then repair or answer each point* against R; B is a reason to test it, not a result.

## The second reading

I (a language model too) read 20 comments and 20 edits, drawn by seed, before seeing their grades (`data/reading.json`, `scripts/reading.py`).

- Comments: 20 of 20 the same (3 met, 17 not).
- Edits: 14 of 20 the same. Five that the grader called useful I called needless (small tests, rewording); one "wrong" I called needless. I found no wrong edit that
  the grader missed. The graders are therefore probably too kind: by my measure nearer 40% than 17% of the other edits would be needless or wrong. That is still under the half that would close the
  idea, but five of eighteen is too few to be sure.
- While the grading ran I saw, for about half of the runs, how many comments were met, not which.

| | Graders | I | The judge |
|---|---|---|---|
| Comment grades: agrees with the graders | - | 20 of 20 | 24 of 24 |
| Other edits: agrees with the graders | - | 14 of 20 | 15 of 24 |
| Other edits needless or wrong | 17% | nearer 40% | 8 of 24, 33% (18 to 53%) |
| Named by B | 15 | - | 14 for certain, 1 partly |

## Did the commit messages hint at the review?

The agent was told that nobody had reviewed the change. I read the title and the commit messages of all 30, as they were shown (`data/after_judge.json`):

- **Three tell of an earlier review**: pennylane-10099 only names one by a person; superset-44091 and superset-44021 tell what earlier rounds, it seems with models, had changed. None speaks of the comments
  that came later, but one message of superset-44091 treats the subject of one of them.
- **Three more hint weakly**: two titles, taken from the merge, are narrower or wider than the first messages (opentelemetry-python-genai-681, basstler-180), and one message credits an automatic repair tool (core-181228).

| Comments met | S | R | S minus R | B named |
|---|---|---|---|---|
| All 30 | 12 of 78, 15% | 13 of 78, 17% | -9 to +5 | 15 of 35 |
| Without the three | 11 of 72, 15% (6 to 28%) | 10 of 72, 14% (6 to 25%) | -3 to +7 | 11 of 29 |
| Without all six | 11 of 65, 17% (7 to 31%) | 10 of 65, 15% (7 to 28%) | -4 to +8 | 8 of 24 |

The size of the effect stays. S is now one ahead instead of one behind, which shows how little separates them. The rule was fixed for all 30, so its outcome stands.

## What each run could read

Always the whole project at that moment, its rules and neighbouring code included, and its history as two commits. 74 of the 75 runs asked for at least one file with the project's
rules. Not there: descriptions and discussions of the pull requests, later history, network.

| # | Pull request | S met | R met | B named | Files | Files with rules | Tests that passed before |
|---|---|---|---|---|---|---|---|
| 1 | xagent-4097 | 0 of 2 | 0 of 2 | 1 of 2 | 4,167 | 9 | 12 |
| 2 | mteb-5378 | 0 of 2 | 0 of 2 | - | 4,150 | 1 | 1 |
| 3 | pennylane-10126 | 1 of 4 | 1 of 4 | 2 of 4 | 1,986 | 4 | 28 |
| 4 | pr-agent-3279 | 1 of 2 (stopped) | 1 of 2 (stopped) | - | 513 | 3 | 3 |
| 5 | basstler-185 | 0 of 2 | 0 of 2 | 0 of 2 | 593 | 3 | 189 |
| 6 | xagent-2104 | 0 of 3 | 0 of 3 | - | 2,445 | 9 | 81 |
| 7 | xagent-2125 | 2 of 2 | 1 of 2 | 1 of 2 | 2,460 | 9 | 32 |
| 8 | xagent-2421 | 0 of 2 (stopped) | 0 of 2 | - | 2,648 | 9 | 802 |
| 9 | harness-sdk-4348 | 1 of 2 | 1 of 2 | 1 of 2 | 2,529 | 13 | 7 |
| 10 | basstler-139 | 0 of 12 | 0 of 12 | - | 523 | 3 | 85 |
| 11 | core-181386 | 1 of 2 | 0 of 2 | 1 of 2 | 27,736 | 4 | 13 |
| 12 | mteb-5386 | 0 of 2 | 0 of 2 | - | 4,151 | 1 | 4 |
| 13 | pennylane-10099 | 0 of 2 (stopped) | 0 of 2 | 1 of 2 | 1,984 | 4 | 118 |
| 14 | pennylane-10130 | 2 of 2 | 2 of 2 | - | 1,984 | 4 | 82 |
| 15 | basstler-216 | 0 of 2 (stopped) | 0 of 2 | 0 of 2 | 637 | 3 | 149 |
| 16 | pennylane-10115 | 0 of 2 (stopped) | 0 of 2 (stopped) | - | 1,984 | 4 | 4,710 |
| 17 | opentelemetry-python-genai-681 | 0 of 3 | 0 of 3 | 3 of 3 | 1,001 | 8 | 40 |
| 18 | core-181994 | 1 of 2 | 1 of 2 | - | 27,749 | 4 | 43 |
| 19 | core-181228 | 0 of 2 | 0 of 2 | 0 of 2 | 27,732 | 4 | 36 |
| 20 | basstler-180 | 0 of 2 (stopped) | 0 of 2 | - | 578 | 3 | 86 |
| 21 | NVFlare-5255 | 0 of 2 | 0 of 2 | 0 of 2 | 5,360 | 7 | 14 |
| 22 | harness-sdk-4360 | 0 of 2 | 1 of 2 | - | 2,525 | 13 | 393 |
| 23 | superset-44091 | 0 of 2 | 2 of 2 | 2 of 2 | 10,842 | 8 | 51 |
| 24 | google-cloud-python-18486 | 0 of 2 | 0 of 2 | - | 57,896 | 53 | 64 |
| 25 | basstler-478 | 0 of 4 | 0 of 4 | 0 of 4 | 1,392 | 3 | 177 |
| 26 | deer-flow-5248 | 1 of 2 | 1 of 2 | - | 2,584 | 31 | 69 |
| 27 | superset-44021 | 1 of 2 | 1 of 2 | 1 of 2 | 10,870 | 8 | 28 |
| 28 | deer-flow-5214 | 0 of 4 | 0 of 4 | - | 2,576 | 31 | 312 |
| 29 | deer-flow-5167 | 1 of 2 | 1 of 2 | 2 of 2 | 2,554 | 31 | 406 |
| 30 | basstler-442 | 0 of 2 (stopped) | 0 of 2 (stopped) | - | 1,367 | 3 | 172 |

"Stopped": at 25 minutes; counted with the edits it left.

## Deviations from the plan

1. The end of the runs was set by the account's weekly limit instead of 16:00 UTC, on the coordinator's word and before any grade. All 30 were done in one go; no run was cut off or repeated.
2. `run_tests.py` changed after the plan was pushed: colours off, at most 40 files, and test files run one by one where files of the same name stopped the tests. This touches only the test rows.
3. The arms of basstler-185 and basstler-139 ran without two test libraries, so their tests needed a detour; they were there for the test rows. Some tests of superset, pennylane and basstler-442 fail
   in every state (no database, no browser). Those are not counted as broken.
4. The graders could read the project but no longer its installed libraries, which were deleted to save disk.
5. Published outcomes have mail addresses replaced. Until this was done value by value it had spoiled the form of some files; they were rebuilt from the originals.
6. A dollar figure is missing for the 8 runs stopped without an answer.

## Limits

- **One model everywhere**: author, judge of "led to a change", graders. It may like its own kind of edit. A stronger model may find more.
- **Small**: a difference between S and R under about 12 points would not show, as the plan says; the judge puts it at 10 or more. "Not better" can mean "not seen". Each run was graded once, so one comment more or less means nothing.
- **Not the real author**: the agent met the change fresh, without the author's memory of it. 23 of the 30 may be known to the model.
- **The comments**: the archive misses some, so "before the first comment" may be later than the true first one, and a few are answers in a thread. Many read as if written with an agent's help.
  Two, both in harness-sdk-4348, come from an account that is an AI by its name, which the filter missed; without them S met 11 and R 12 of 76, and B named 14 of 33.
- **Matching is generous in places**: two of the 13 met comments (pennylane-10130) are met by changing the code instead of the test, which made the comment needless.
- No reviewer's time was measured.

## After the judge

The first version of this text (commit bb8ca6fb) said or did the following, which was wrong or too strong:

- `report.html` copied two review comments while this text said that none are kept here. They are now described in plain words.
- "No better" for S. It is "not seen to be better".
- A difference under about 7 points would not show. The plan had said 12, and I had changed it without saying so; 7 is only half the width of the range.
- A second look does nothing for "exists already or belongs elsewhere", or for "design". The first is not shown (see the groups), the second was never a group.
- "25 cents and 2 minutes": the 2 minutes were a median and the price left out the stopped runs. "Wrote twice as much" is true of added lines only.
- Tests that the runs removed or renamed, and the comments of an AI account, were not reported; "four failing tests" were 11 in four pull requests.

## Money

| | Dollars |
|---|---|
| Choosing comments, memory question, pilots | 4.61 |
| 67 counted runs with a price | 19.37 |
| 8 stopped runs without a price, guessed from their length (at most 12) | about 4 |
| Grading | 12.11 |
| **All** | **about 40 of 45** |

## Again

`python3 scripts/analyse.py data` recomputes every number of the tables from the raw data; `python3 scripts/reading.py compare data` the agreement. To start from nothing: `archive.sql`, `select_pull_requests.py`,
`choose_pull_requests.py`, `order_and_foreign.py`, `prepare_repository.py`, `build_libraries.sh`, `test_memory.py`, `run_arms.py`, `run_tests.py`, `grade.py`, each with its use at its top. The
texts of the comments are not kept here, only their numbers in the archive and what each asks for in the model's words. The model is named by environment variables.
