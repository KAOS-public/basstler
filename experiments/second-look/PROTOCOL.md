# Does a second look by the author repair what reviewers would ask for? The plan

Written and pushed before the first counted run. Later changes are listed at the end, with their reason.

This is the first stage (30 pull requests) of proposal 1 of `experiments/reviewing-new-code` (commit 66c535e8).

## Question

An agent wrote a pull request. Before a reviewer is asked, one sentence sends the agent over its change once more. How many
of the comments that reviewers really made, and that led to a change, are then already met? What else does the agent change, and is it right?

## Arms

The same mid-size language model at the same effort in every arm, each run in a fresh copy of the project. The prompt
(`prompts/task.md`) is the same except for one sentence:

| Arm | Sentence |
|---|---|
| **S**, the full sentence | "Before you ask for review, read every new function as a stranger would, try every example in the documentation, look for code the project already has, and fix what you find; break each new line that matters once, and add a test where none notices." |
| **R**, the simplest rival | "Review your change once more and fix what you find." |
| **B**, only a list | "Do not change any file. Review your change once more as a strict reviewer would, and list every finding: the file, the line, what is wrong and what you ask for." |

S is proposal 1 word for word plus the half sentence of idea 2. B shows how much is lost between finding and fixing. It cannot win or lose
the test, so it runs only on every second pull request (the odd places of the order), to save time and money for S and R.

## What a run sees

- The whole project as it stood at the first review comment, in two commits: the project before the change, and the change. No later
  history, no comment, no mention that comments exist, no network for its commands. The project's contributing guide, instructions for agents
  and neighbouring code are in the folder, and the prompt says to keep to them (the same words in all arms). What was there is listed per pull request in the README.
- The title, and the author's own commit messages up to that point. The archive no longer holds descriptions of pull requests, so the
  messages stand for them. The title comes from the merge and may have been reworded later.
- The project's libraries, as far as they could be installed, so it can run tests.
- Nothing of this experiment: its folder, other runs, the machine's settings, memory and servers are hidden (`scripts/apart.sh`).

## Pull requests

- **Source**: the public copy of GH Archive (`scripts/archive.sql`) for line comments, plain `git` for code. Comments of this repository come
  from its own GitHub interface.
- **Projects**: Python projects with at least 8 pull requests with 2 or more line comments by people, and at least 6 reviewers,
  since 1 September 2026, whose tests need no graphics card or large service (chosen by hand from the list of the query). 24 projects at first; they gave only 18 pull
  requests, so 8 more projects from the same list were added, before any run, and drawn after the first ones.
- **Fits**: merged; all its commits are of 1 September 2026 or later; 30 to 700 added Python lines, at most 20 files; a new function or
  class; at least 2 first comments of a thread by a person who is not the author (this repository: any person, because
  its reviewer's account also opens pull requests) on Python lines that exist at the start.
- **Start**: the commit of the first line comment of anybody, programs included.
- **Led to a change**: the model compared the commented with the merged version (`prompts/judge-change.md`). Kept are comments that ask for something and whose
  point the merged version meets, as asked or in another way. At least 2 are needed. No person checked this.
- **Draw**: seed 20261224; first the ones that lie wholly after October 2026, then the others; at most 4 of a public project and 6 of this
  repository, until there are 24 and 6.
- **Order of the runs**: after every four public pull requests one of this repository, each in the order drawn. All arms of one pull request are
  run before the next one.
- `data/pull_requests.json` lists the 30. The three pilot cases (`data/pilots.json`) are never counted.

## Has the model seen them?

The model names October 2026 as the end of its knowledge. Seven of the 30 (six of this repository, one public) were written wholly after that month. The archive
holds too few later comments for more. So the model was asked, for each of the 30, to write the merged lines from memory
(`scripts/test_memory.py`; `data/memory/`). It claimed to remember none and gave no line. No pull request is therefore set apart as "known"; the
numbers are still given for the seven alone. This test can miss a memory the model does not report.

## Measures

1. **Main: comments met.** Share of the kept comments that the run's edits fully meet (`yes`). `partly` is given beside it. For B: share that an entry
   of the list names. Each comment weighs the same; also given with each pull request weighing the same.
2. **By group of comment**: (a) a fixed rule could have raised it, so a linter would be cheaper; (b) it exists already or belongs elsewhere;
   (c) all others. The gain worth having is in b and c. The groups repeat badly between two readers in an earlier study (kappa 0.46 for "who could have raised it"),
   so no conclusion rests on them alone.
3. **Luck**: each run's edits are also held against as many kept comments of other pull requests of the same project (fewer or none where the project has no others),
   mixed into the same list. Those comments are mostly about other files, so this finds a grader that says yes too easily, not every kind of luck.
4. **Other edits**: edits that meet no comment, even partly: `useful`, `needless`, `wrong` (`prompts/grade-edits.md`).
5. **Tests**: the test files the pull request or an arm touched, and those named after a changed module, run before and after. Broken: passed before,
   does not pass after.
6. **Size**: lines added and removed by the run, beside the size of the pull request. **Cost and minutes** per pull request.

## Grading

- Two fresh runs of the model per graded run. The first reads the project with the edits and gives each edit a verdict; it does not know that
  comments exist. The second gets the edits without verdicts and the shuffled comments. Neither is told the arm. The kind of list shows that B is
  a list; and S can perhaps be guessed from many new tests.
- The graders are the same model as the arms, because a larger one does not fit the money. They may like their own kind of edit.
- I read 40 graded items, drawn at random with the seed (20 comments, 20 edits), without looking at the verdict first, and report how often I agree. I am a language model too.

## Stop rule

Close the idea if, over all pull requests done,

- S meets fewer than 1 in 10 of the comments; or
- more than half of S's other edits are needless or wrong; or
- S does not meet more comments than R. Then R, the shorter sentence, is the finding, if R itself passes the first two.

## What 30 can show and cannot

About 80 comments, 2 to 12 in each pull request. An interval for a share comes from drawing whole pull requests again (10,000 times); expect about 8 points
to each side around 15%. So 30 can show that S is clearly below or above 1 in 10 only when it is near 0 or above 20%. A difference between S and R smaller than about 12
points will not show; "S is not better than R" can then also mean "not seen". It can show well whether most other edits are needless. It cannot show
anything about a reviewer's time. A cited study found that a model raised about 10% of what people raised; about that much is to be expected.

## Running

- At most 2 runs at once; 25 minutes and 1.50 dollars at most for one run. A run stopped there counts with the edits it left.
- **Repeats, the same rule for all arms**: a run cut off by the service, by the account's limit or by the machine is thrown away and repeated from its
  start in a fresh copy. A run that ends by itself is never repeated, whatever it did. Repeats are counted in the README.
- No counted run starts after 16:00 UTC on 23 December 2026 in this first go, because the account's weekly limit may be reached. If the 30 are not done then,
  the complete groups are reported and the rest is left undone or continued later under the same rules.
- All model runs together, pilots and grading included, cost at most 45 dollars.
- No case, prompt, sentence or measure changes after this commit. A fault found later is reported.

## Changes after the push

All of these were made before any grade of a counted run was made or read.

- **When runs start and when the first go ends** (23 December 2026, 15:25 UTC, 15 pull requests finished). The limit "no counted run starts after
  16:00 UTC" is replaced by the account's own count of its weekly limit, which is what the hour stood for. It is read before every run. From 80% used on,
  no new pull request is started and only the open one is finished; from 88% on, nothing starts. What is then missing runs after the weekly limit
  starts anew (25 December 2026, 03:00 UTC), with the same prompts, order and rules.
- **Nothing is graded between the two goes.** The protocol allowed to report the complete groups after the first go. Instead all 30 are graded together
  after the last counted run, so that no known grade can touch a later run or grade.
- **The project's tests** (`run_tests.py`): colours in the output are switched off, because they hid the outcome of tests from the script; and when more
  than 40 test files match the changed files by name, only those in a matching folder are run, because one project has hundreds of files of the same name.
- **No second go was needed** (17:45 UTC): all 75 runs ended with 77% of the weekly limit used. The grading started after the last of them.
- **Graders** (`grade.py`): a grader that is cut off or returns no list leaves no grade and is started again; before, it stopped the whole script.
- **The project's tests, again** (before any total was computed): where files of the same name in several packages stop the tests before the first one, each file is
  run on its own. Four pull requests were tested again for this.
- **Added numbers, not planned**: B minus R on the same pull requests, and the total of the money.
- **After the judge's report** (`JUDGE.md`, after the first version of the README): the counts without the pull requests whose messages tell of an earlier review, with any hint of one, or with a
  stopped run; without the comments of an AI account; and the tests a run removed or renamed. No run and no grade was made again.
