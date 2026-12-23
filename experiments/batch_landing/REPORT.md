# Landing pull requests in batches: the report

23 December 2026. The hypothesis was committed first: [HYPOTHESIS.md](HYPOTHESIS.md). Nothing here merges on GitHub.

**In one line:** the hypothesis is refuted, and on two real batches of today the command does **no better than merging the batch by
hand** into one pull request. Its one advantage, naming which pull request breaks a batch, was not needed there.

Corrected the same day after an independent check, which repeated the replay with a simulation of its own (55 batches, 0.95).

## The problem

A pull request is merged only once `main`'s tests have passed for the one before it, about 18 minutes each time. The wait cannot
be skipped: two changes can merge without a conflict and still break the tests together.

## The idea

`basstler land batch 12 15 18` merges the pull requests one after another onto the current `main` in a scratch copy, and runs the
tests they can affect **once**, on the result.

- One that conflicts in text is left out, and its files are named.
- If the tests fail, it finds the **culprit**, the pull request the tests start failing with, by testing half of the batch, then
  half of what is left, and so on. It drops that one and tests the rest again.
- `basstler land finish` lands what was checked and refuses if anything moved since. It writes only to a bare repository (one
  without working files) on this machine, and prints what it would run on GitHub.

## The result against the numbers committed first

Replay of the 58 pull requests merged from 20 to 23 December, with GitHub's recorded times:

| Number | Target | Measured | |
|---|---|---|---|
| Hours waited, batches against one by one (both simulated) | at most 0.50 | **0.95** (16.8 h against 17.7 h) | missed |
| Hours waited, batches against the recorded ones | at most 0.50 | **1.05** (16.8 h against 16.1 h) | missed |
| Landed batches whose tree is known to fail | 0 | **2** of 44 with a known result | missed |
| Planted batches in which exactly the culprit is dropped | all, at least 3 | **3 of 3** | met |
| Landing after a head, the base, the tree or a result changed | always refused | refused in every case tried | met |

The two ratios the hypothesis promised without a target: **1.78** of the recorded hours if `main`'s own run after each batch is
awaited too, and **0.92** of one by one if a pull request is ready only once its final commit passed.

**Why so little is saved:** one pull request was merged per 83 minutes on average, and a test run takes 18. They fell into 55 batches,
the biggest of 3. Counting each as ready the moment it was opened still gives 0.93. The two failing trees failed **only on
Windows**, where this command does not test.

## The simplest rival: one pull request that merges the batch by hand

Two such batches landed today, after the hypothesis was written: pull requests 597 and 614, with 17 pull requests each. The
command was given the same commits on the same `main`; only merging was compared, not testing.

| | By hand (597, 614) | `land batch` |
|---|---|---|
| Landed in the first round | 17 and 17 | 16 and 16 |
| Conflicts | one each, resolved by hand | one each, **left out**: 563 and 607, with the right file named |
| Test runs | one each on GitHub, Windows included | one each, Linux only, then one more round for the one left out |
| From opened to merged | 27 and 15 minutes | not measured |
| Finds the culprit if the tests fail | no, a person reads the log | yes |

The trees differ only in what 563 and 607 bring. Both conflicts were lists that each side had added a name to, and keeping both names
was the whole fix. Leaving such a pull request out costs a second round: it is brought up to date and tested again, 14 to 27 minutes
going by the two batches above. The command cannot take a resolution.

One by one, those 34 would have taken about 10 hours (34 times 17.8 minutes; arithmetic, not measured).

**But both batches happened to pass.** The Linux test run of 32 of the 34 members was cancelled on the commit that landed, and 29 never
passed on any commit. For those the batch was the first full test, and a red one would have had up to 17 suspects. So "by hand is
as good" rests on two lucky cases.

## Recommendation

**Drop it as the way to land.** When a dozen wait, merge them by hand into one pull request: it covers Windows and keeps every
change. Let each member's own tests finish first, or accept that a red batch names no suspect. Worth keeping, as small pull requests:

1. **Bug fix, ready on `experiment/suite-run-own-checkout`:** the affected-tests runner, started inside checkout B for checkout A, installs
   B's code, runs A's tests against it and reports a pass. Seen with A's code broken on purpose: 71 tests passed.
2. **Bug fix:** the notes test stops reading the cloud session's variable. It changes an existing test, so the owner decides.
3. **Only once a hand-made batch has failed:** a command that finds the culprit, given the failing tests alone.

Merging a list and naming the conflicts needs no command: a loop of about five lines around `git merge-tree` gives the same trees for
597 and 614 and names the same two files, in 0.2 seconds each (`merge_list.sh`).

The rest is detail.

## Try it

From a clone of the repository, on this branch, after `uv sync`. The first line only asks which ones merge together (10 seconds for
50 pull requests); the second also tests them, and takes as long as the test suites do:

```
uv run basstler land batch 454 480 486 500 543 --command true
uv run basstler land batch 454 480 486 500 543 --pytest-arguments="-n 2"
```

Real output for these five, with only the two test files that failed as the check (paths and two lines
shortened). `main` has moved since, so a run now can end differently:

```
passed: #486, #500, #543 on main at f5622eafe2d728d18bdaadb458cf2bca61564c58
  dropped #454: test_file.sh .../test_item_session.py fails with it on top of the base alone, found in 4 further runs
  dropped #480: test_file.sh .../test_skill_document_sizes.py fails with it on top of the base alone, found in 4 further runs
```

## More on the replay

- **The two failing trees** are 513 and 534. Every failure of `main` in those days was on Windows only, so this command would have
  landed both.
- **Making pull requests wait on purpose** for 2 hours gives 0.44, with batches of up to 7. Do not count on it: it was tried after seeing
  the first result, it uses a rule for "ready" also chosen then (tests passed, whatever the ready mark says), 10 of its 20 trees were
  never tested, it is 0.89 of the recorded hours if `main`'s run after each batch is awaited too, and each change lands 1.7 hours
  after it is ready instead of 0.4.

## Where the command did help

Five open pull requests, all still drafts, had passed their own tests. On `main` as of this morning (`f5622eafe`) they merge without a conflict,
yet 2 of the 16 test suites fail. Nobody planted this:

- **454** passed on 18 December. Its new test calls a class in a way `main` stopped allowing on 21 December.
- **480** passed on 22 December. It makes a document longer than its limit of 20,000 characters, which `main` has nearly reached since.

Each fails with `main` alone, so bringing it up to date and testing it would show the same. The full check stopped being practical
here: one suite took 62 minutes on this busy machine, and the search repeats whole suites. I stopped it after the 16 suites and
searched with the two failing test files instead, which took 46 seconds. In between, 486 had moved: the suites ran on its commit
`7871c9fcf`, the search on `fb37dbe7e`. Neither culprit is 486.

## What it costs and does not do

- With one culprit, a batch of *n* needs about 3 + log2(*n*) runs. A batch of 4 took 5 runs, **more than** the 4 of one by one. It pays
  from about 7. In the replay, one batch of 55 held a real culprit.
- Several changes share one release, and if `main` turns red after all, the whole batch is suspect.
- Of two changes that break each other, the later one is dropped, whichever is at fault.
- It tests one Python version on Linux. It does not check that a pull request is ready or approved, and one built on another brings
  the other's commits along without a word.
- A test that fails once and then passes ends the check as "unstable": nobody is blamed and nothing lands.
- It can wrongly say "`main` itself fails". That happened once, when my own `--command` needed a file that only 454 adds.
- In a Claude cloud session, one existing notes test fails on `main` itself, as it reads `CLAUDE_CODE_REMOTE`. The runs here unset it.
- A refusal is printed below a Python traceback, with exit status 1.

**Planted or real:** the three planted batches are one pair (older commits of 483 and 486, which break 8 tests together) in three
arrangements, not three different breakages. The recorded times, 597, 614, 454 and 480 are real.

## Where each number comes from

| Numbers | Raw data in `data/` | Recomputed by |
|---|---|---|
| The replay | `history.json`, `replay.json` | `collect_history.py`, `replay.py` |
| The planted batches, refusals | `planted/` | `planted_batches.sh`, `notes_suite.sh` |
| 597 and 614 | `case_597*`, `case_614*`, `hand-made-batches-*.tsv` | `landed_batch.sh`, `merge_list.sh` |
| How far apart they came | `opened.tsv` | `spacing.py` |
| The five and the 50 open ones | `open_on_23_december/` | `land batch`, `test_file.sh` |

Times on this machine were taken with a load of 7 to 19 on 4 cores, as other work ran beside them. They are rough, and none is used in
the replay.
