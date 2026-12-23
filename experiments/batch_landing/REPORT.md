# Landing pull requests in batches: the report

23 December 2026. The hypothesis was committed first, in [HYPOTHESIS.md](HYPOTHESIS.md). Nothing here merges on GitHub.

**In one line:** the hypothesis is refuted for the week it was tested on. The command works and is worth landing for the
days when many pull requests are waiting at once, as they were this morning.

## The problem

A pull request is merged only once `main`'s tests have passed for the one merged before it, about 18 minutes each time.
The wait cannot be skipped: two changes can merge without a conflict and still break the tests together.

## The idea

`basstler land batch 12 15 18` merges the pull requests one after another onto the current `main`, in a scratch copy, and
runs the tests that can be affected **once**, on the final result.

- One that conflicts in text is left out at once, and its files are named.
- If the tests fail, the command finds the **culprit**, the pull request the tests start failing with. It tests half of the
  batch, then half of what is left, and so on. It drops that one and tests the rest again.
- `basstler land finish` lands what was checked, and refuses if anything moved since. It writes only to a bare repository (one
  without working files) on this machine, and prints what it would run on GitHub.

## Try it

From a clone of the repository, on this branch, after `uv sync`:

```
uv run basstler land batch 454 480 500 --pytest-arguments="-n 2"
```

Add `--command true` to see only which ones merge together: 50 open pull requests took 10 seconds. To land the result:
`git clone --bare <repository> scratch.git`, fetch `refs/pull/*/head` into it, then `uv run basstler land finish --into scratch.git`.
Real output, from a batch with 486 planted as the culprit:

```
passed: #543, #561, #480, #500 on main at f5622eafe2d728d18bdaadb458cf2bca61564c58
  step experiments/batch_landing/notes_suite.sh: exit 0 after 104.2 s
  dropped #486: experiments/batch_landing/notes_suite.sh fails with it on top of #543, #561, found in 3 further runs
  left out #496: conflicts in packages/notes/src/basstler/review_comments/exceptions.py, ...
```

## The result against the numbers committed first

| Number | Target | Measured | |
|---|---|---|---|
| Hours waited, batches against one by one (both simulated) | at most 0.50 | **0.95** (16.8 h against 17.7 h) | missed |
| Hours waited, batches against the recorded ones | at most 0.50 | **1.05** (16.8 h against 16.1 h) | missed |
| Landed batches whose tree is known to fail | 0 | **2** of the 44 with a known result, of 55 | missed |
| Planted batches in which exactly the culprit is dropped | all, at least 3 | **3 of 3** | met |
| Landing after a head, the base, the tree or a result changed | always refused | refused in every case tried | met |

The hours come from GitHub's recorded runs for the 58 pull requests merged from 20 to 23 December, not from this machine.

**Why so little is saved.** Pull requests rarely waited for each other: the 58 fell into 55 batches, the biggest of 3. In 49 of
the 58 the ready mark was set within 2 minutes of the merge, so the queue itself may have decided when they became ready. The
record cannot show how long they would have waited otherwise. Ignoring the mark gives 0.93.

**The two failing trees** are 513, which really broke `main`, and 534, whose failure was a test that depends on timing. Both landed
alone, not in a mix. All three failures of `main` in those days happened **only on Windows**. This command tests on Linux only,
so it would have landed them.

## Making pull requests wait on purpose

This was added after seeing the first result, so it is a lead, not a proof.

| Let them gather for | Batches (biggest) | Hours waited, against one by one | Mean hours from ready to landed |
|---|---|---|---|
| no time | 52 (3) | 0.93 | 0.4 |
| 1 hour | 31 (5) | 0.62 | 1.2 |
| 2 hours | 20 (7) | 0.44 | 1.7 |
| 4 hours | 15 (10) | 0.37 | 3.1 |

Half is reached at batches of up to 7, and each change then lands over an hour later. If `main`'s own run after each batch is
awaited as well, 2 hours give 0.89 of the recorded time, so nearly nothing.

## A real batch, this morning

At 09:04 UTC pull request 597 landed 17 pull requests with one test run and one conflict resolved by hand. It was merged 27
minutes after it was opened; 17 runs of 17.8 minutes one after another would be about 5 hours (arithmetic, not measured).

`land batch`, given the same commits on the same `main`, lands 16 and leaves out **only 563**, naming the one file. The two trees
differ in 563's three files and nowhere else. Merging 563 as well leaves only the hand-made resolution as a difference.

563 and 558 each add one option to the same list, and keeping both is the whole fix. Leaving 563 out costs a second round:
someone brings it up to date, its tests run again, and it takes one more run of about 18 to 24 minutes for five conflicting lines.
The command cannot take a resolution today. A person can, as 597 did, by opening one pull request that holds both.

@@OPEN@@

## What one culprit costs

A failing batch of *n* needs about 3 + log2(*n*) test runs in all. A batch of 4 with a culprit took 5 runs, **more than
the 4** of landing one by one; the gain starts at about 6. In the replay, one batch of 55 held a real culprit.

## What is lost

- One release for several changes, instead of one each.
- If `main` turns red after all, every pull request of the batch is a suspect.
- Of two changes that break each other, the later one in the list is dropped, whichever is at fault.

## What it does not do

- It tests on Linux, with one Python version. Windows is not covered, and that is where this week's failures were.
- It does not check that a pull request is ready or approved; whoever types the numbers does.
- A pull request built on another one brings the other's commits along without a word.
- A test that fails once and then passes ends the check as "unstable", with nobody blamed and nothing landed.
- A refusal is printed below a Python traceback and ends with status 1, not with a status of its own.
- In a Claude cloud session one existing test of the notes suite fails on `main` itself
  (`test_printing_the_status_with_record_keeps_the_plugin_for_the_site`), as it reads `CLAUDE_CODE_REMOTE`. The first planted run
  therefore ended as "main itself fails", blaming no pull request, which was right. The runs reported here unset the variable.

## What is real and what is planted

- **Real:** the recorded times, the commits, the conflicts, batch 597, and today's open pull requests.
- **Planted:** the three failing batches. They use real older commits of 486 and 483, which do break 8 tests together, set beside
  harmless pull requests. It is **one** pair in three arrangements, not three different breakages. Today's 486 is fixed.
- The test suite adds small made-up projects: a culprit at each position, one failing alone, and two culprits.

## Recommendation

**Split and land the checking half; drop the promise of halving the wait.** Batching does not help when pull requests become ready
one at a time. It helps when a dozen wait together, and the text check alone answers "which of these merge together" in seconds.
Do not make landing wait on purpose without trying it for a week. The pull requests it would become:

1. A suite run uses its own workspace instead of the current directory (a bug fix, useful alone).
2. The notes test that reads the cloud session's variable stops doing so (a bug fix, useful alone).
3. `land batch` that only merges and names conflicts, without tests.
4. Testing the batch once and keeping the record.
5. Finding and dropping the culprit.
6. A Windows run as one of the batch's steps, started on CI. **Without it, do not trust a pass.**
7. Taking a hand-made resolution for a conflict, for cases like 558 and 563.
8. `land finish` for GitHub, with a readiness check, only once 1 to 6 have been used for a while.

## Where each number comes from

| Numbers | Raw data | Recomputed by |
|---|---|---|
| The replay | `data/history.json`, `data/replay.json` | `collect_history.py`, `replay.py` |
| The planted batches | `data/planted/` | `planted_batches.sh`, `notes_suite.sh` |
| Batch 597 | `data/case_597*` | `case_597.sh` |
| Today's open pull requests | `data/open_on_23_december/` | `basstler land batch`, with the numbers in the records |

Times on this machine were taken with a load of 7 to 17 on 4 cores, as other work ran beside them. They are rough, and none of them is
used in the replay.
