# A pull request's own tests, run on both sides: report

**Result: refuted. Do not land it.** The before and after it shows is right, but the page
misleads on about half of the pull requests and helps on about one in eight.

## The problem and the idea

A reviewer reads what a pull request says it changes, and a diff. Neither shows the change
happening. The pull request's own new and changed tests might. So the tool runs only those
tests, on the code before the change (*base*) and after it (*head*), and shows what came back
differently on one page.

Two ways were built and measured on the same 32 *held-out* pull requests, which nobody opened
before the tool was frozen (commit `ecd852bb3`):

- **Plain**: per test, what pytest says on each side.
- **Values**: Plain, and what each changed function gave back for the same call on both sides.

Each test gets one label: **Different** (its own check comes out differently), **Raised
before** (existing code raised an error before the change), **New** (it needs something the old
code does not have), **No difference seen**, or **Not known**, with the reason.

## Try it

    basstler own-tests 667            # add --values for the second way

It runs the pull request's code, so use it only on a machine without secrets.

## The measures

Each share has its 95% interval in brackets. The goals were set before anything was built.

| Measure | Goal | Plain | Values |
| --- | --- | --- | --- |
| 1. Something correct to show | at least 50% | 15 of 32, 47% (31% to 64%): **missed** | 14 of 32, 44% (28% to 61%): **missed** |
| … after repairing a crash on #407 | | 16 of 32, 50% (34% to 66%): just met | 15 of 32, 47% (31% to 64%): missed |
| 2. Right label and cause, checked by hand | at least 95% | 57 of 66, 86% (76% to 93%): **missed** | labels as in Plain; 16 of 20 changed values confirmed, 4 not reached by hand |
| … only Different and Raised before | none wrong | 30 of 30 (89% to 100%): **met** | not checked apart |
| 3. Known ways to be fooled, as small cases | all | 18 of 18, and one more for the crash: **met** | the same cases |
| 4. Time, environments installed | half under 2 minutes, nine in ten under 5 | median 36 s; 72% (55% to 84%) and 97% (84% to 99%): **met** | median 37 s; the same shares: **met** |
| 5. Useful to a fresh reader | at least 40% | 4 of 32, 12% (5% to 28%): **missed** | 5 of 32, 16% (7% to 32%): **missed** |
| 5. Misleads a fresh reader | at most 5% | 17 of 32, 53% (36% to 69%): **missed** | 18 of 32, 56% (39% to 72%): **missed** |
| Values is worth its code | useful on 15 points more, misleads no more often | | 3 points more, and misleads more often: **no** |
| Size without tests | under 1,200 lines | 3,191 lines: **over** | 610 more |

Missing 1, 2 or 5 refutes the idea; it missed all three. The median load of the 4 cores was
3.8 for Plain and 4.0 for Values.

**The result does not hang on strict checking.** Before anything was checked, readers called
Plain useful on 8 of 32 (25%) and misleading on 10 of 32 (31%).

## What we learned

**The before and after was right, but it is not what helped.** All 4 useful Plain pages were
useful because of a side list: *changed functions none of these tests ran*. The before and
after told a reader something true, useful and new on two pages: #667, only with Values (a lost
note had been reported as "unchanged"), and #614, whose page also misled.

**Why Plain misled**, one main cause for each of the 17 pages:

| Pages | Cause | Kind |
| --- | --- | --- |
| 5 | A function is listed as "not run", but a test runs it in a child process (#411, #678, #684, #418, #597) | defect |
| 3 | "Two runs disagree" is false: the time limit cut one run off (#485, #671, #642). Also the cause of 8 of the 9 wrong lines in measure 2 | defect |
| 3 | A sentence from a test's docstring, used as its title, reads as a false claim (#614, #644, #434) | idea |
| 2 | The error before the change comes from the test's own new stand-in or input, not from a real fault (#655, #407) | idea |
| 1 | A renamed class is shown as something new (#478) | idea |
| 1 | A weak test passes on both sides, so a real repair looks like none (#687) | idea |
| 1 | The change is in the test helpers, which both sides take from the new code (#633) | idea |
| 1 | "Nothing to run", though a changed fixture feeds tests (#622) | defect |

Repairing every defect would still leave 8 of 32 (25%) misleading, against a goal of 5%.

## What it does not do, and what to know

- The readers and the checkers are language models, not people.
- Measure 3 covers only the ways to fail that were known beforehand. The table above shows new
  ones that no case covers.
- Six pull requests ran into the tool's limit of 240 seconds for all runs. The time goal is met
  only because of that limit; the tests left over are "Not known".
- Values changes the program it watches: on #418 it read an enum too early, and test files
  that load without it no longer loaded. This is not repaired.
- The tool leaves child processes of tests running. Two had to be stopped by hand.
- The code breaks some of the repository's own rules: 22 docstrings are missing, and one file is
  read without `TextFile`.
- One crash was repaired after the freeze (`8ccf4b9e5`). Everything else is as frozen.
- Python and pytest only.

## Recommendation: drop

Nothing here should be split and landed. The hypothesis was that before and after helps a
reviewer; measured, it almost never told one something new.

One thing might deserve a separate question: which changed functions no test of the pull
request runs. It gave all 4 useful pages, and 5 of the misleading ones. Before writing any code
for it, try an existing coverage tool that follows child processes.

## Check the numbers

`python experiments/own-tests-both-sides/measures/count_results.py` recomputes every share from
`results/`; its output is in `results/numbers.txt`. `readers/README.md` says how the readers
were asked and what counts. The numbers of Values need its recorded pages; where they are not
stored, the script says so. The script checks a known answer first, and the other measuring
scripts store the output of their control beside their results.
