# Behaviour diff: what changed code now does

An independent judge agrees not to land it and corrects two claims below: see [JUDGE.md](JUDGE.md).

**In one line:** a difference on the page is almost always real, but basstler's own tests already catch
as many changes as it shows. Do not land it as a check.

**Problem.** A diff shows how the text of a function changed. A reviewer wants to know what the
function now does differently, and for which inputs.

**Idea.** Make the same real calls before and after a pull request, and show what came out:
this input, result before, result after; or "same on 14 calls"; or "no call to compare". No
language model decides anything. The calls come from three places: **A**, the same tests run on both
commits; **B**, a recorded call made again by itself; **C**, made-up inputs near the recorded
ones. Each commit is run twice: what differs between two runs of the *same* commit, such as a
time, is *noise* and is hidden.

**Try it** in a checkout of basstler with this branch installed; it writes a page and a JSON file:

    basstler behaviour-diff 525

## Result

Tuned on pull requests #498 to #520 only, measured on #521 to #560: 32 merged ones, of which 25
change a function, 120 functions in all. In brackets the range the true share very likely lies in.

| Fixed beforehand | Result | |
| --- | --- | --- |
| 1. A difference, or the same on 3 calls or more, for at least 50% of the changed functions | 81 of 120 = 68% (59% to 75%) | met |
| 2. At least 80% of 60 or more planted changes shown | 73 of 83 = 88% (79% to 93%) | met |
| 3. At most 5% of the functions edited without effect shown as different | 1 of 120 = 1% (0% to 5%) | met |
| 4. Under 10 minutes for each pull request | 31 of 32; #527 took 13 min 45 s on a busy machine (load 9 to 10 on 4 cores), and 5 min 46 s when measured again on a quiet one (load 2) | refuted by the first measurement, which counts |

A *planted change* is a small change of behaviour made on purpose, such as a condition turned
around. **The point was the gain over the tests, and there is none:**

| | caught by the tests | missed by the tests |
| --- | --- | --- |
| shown on the page | 68 | 5 |
| not shown | 8 | 2 |

The tests catch 76 of 83 = 92% (84% to 96%). `PROTOCOL.md` says beforehand that the idea is
refuted when the page shows no more than the tests catch. **So as a way to find what tests
miss, it is refuted**, at least for a project tested as thoroughly as basstler.

- **A does nearly all the work**: alone it answers for 79 of the 120 functions and shows 72 of
  the 83 changes. B alone: 35 and 34. C alone: 44 and 31.
- **46 of the 83 planted changes are "returns nothing"**, which is easy to see. Without them:
  31 of 37 = 84% (69% to 92%).
- **Noise judged wrongly**: one function edited without effect, and one of the 49 shown as
  different on the real pull requests (#551). Both texts hold basstler's own version number.
  None of the 10 missed changes was hidden as noise.
- **The answer seems to depend on how busy the machine is.** The search for tests ends after 200
  seconds, so a slow machine reaches fewer; the repairs in between may also play a part.
  For #527 the first run showed 4 differences in 17 functions, the run on the quiet machine 16. The
  12 new ones are real: tokens are now masked in messages. For two of them the first run had
  said "same" on 3 and 5 calls, which was wrong comfort. Only #527 was measured twice, so how
  often this happens is not known. The table holds the first run.
- **Why 10 were missed**: in four, tests could not even be loaded, so there was no call; in two, the
  inputs differed, probably by the version number; two drop a setting for stopping background work,
  which no result shows; in two, no recorded call had an input for which it matters.

## What it does not do, and what was not measured

- It sees only calls that tests make: 20 functions had none, 19 only one or two.
- It runs the code of the pull request, so it needs a machine without credentials. Recorded values
  can hold settings of the machine.
- It **crashed on three pull requests** it was not tuned on (#533, #545, #554). Each was repaired, the
  last at the second try, so the numbers come from several versions of the tool. Measuring the
  earlier ones again with the last version was planned and done for #527 only.
- Not measured: #523 (1977 functions changed mechanically); functions a real pull request only moved
  or reformatted, as there were none; 21 of 104 planted changes, left out at random when time ran
  out; planted changes with the command's own search for tests; whether a reviewer understands a
  change faster with the page.
- Three files that run inside the compared commits read and write text directly, as basstler's helper
  may be missing there. `basstler code-rules check` reports these and smaller points, such as
  missing docstrings; the owner has to decide.

## Recommendation

**Do not land it now.** What may be worth something is the page as a help for reading. Show pages
like the one of #525 to a reviewer first. If they help, go on with way A alone, in three small pull
requests: record the calls of given functions in a test run; pair the calls of two commits and
hide the noise, the version number too; the page and the command, which must say when the search was cut short. If they do not help, drop it.

## Check the numbers

`python experiments/behaviour-diff/summary.py experiments/behaviour-diff/results` prints them from
the files `measure.py` wrote. Deviations from the plan are at the end of `PROTOCOL.md`.
