# Behaviour diff: protocol

Written and pushed before anything was built. The numbers below are never changed; a
deviation is noted at the end of this file, with its date and reason.

## Problem

A diff shows how the text of a function changed. A reviewer wants to know what the function
now does differently, and for which inputs. Today they work that out in their head, or trust
the tests, which stay silent about a change nobody asserted.

## Hypothesis

Running the same real calls against each changed function before and after a pull request,
and comparing what came out, shows what the change does for most changed functions, shows
changes the tests do not catch, and stays quiet when the behaviour did not change. No
language model decides anything.

`basstler behaviour-diff <pull request, or base and head>` writes one HTML page and one JSON
document. Three ways of getting the calls are built and compared:

- **A, both runs**: the same tests run on both commits; each call of a changed function is
  recorded and paired with its counterpart.
- **B, replay**: calls are recorded once, on the base, and the recorded arguments are given to
  both versions of the function alone, outside the test.
- **C, made-up inputs**: new arguments are made from the type hints, near the recorded ones,
  for functions that are safe to call.

## Terms

- **Changed function**: a function or method in a Python file under `packages/*/src` or
  `scripts/` that exists at base and at head, and whose syntax tree without docstrings
  differs. A function inside another belongs to the outer one. A function that moved to
  another file is matched when exactly one removed and one added function share its qualified
  name. Helpers of the tests (`test_support/`, `tests/`) are not counted.
- **What a call did**: what it returned, yielded or raised, what it changed in its arguments,
  what it printed, and the files and processes it touched.
- **Same on n calls**: n recorded calls exist on both sides, and none differs.
- **Real difference**: one the change of the code causes. Everything else is noise.

## Sample

- Tuning, the only pull requests looked at while building: merged ones numbered 498 to 520.
- Held out, first seen by the tool when it is measured: merged ones numbered 521 to 560.
- #523 changes 813 files mechanically. It is reported on its own and is in no total.
- Base is the merge commit's first parent, head is the merge commit.
- The tool is frozen in a commit before the first held-out run, and the report names that
  commit. A crash found on the held-out pull requests may be repaired; both results, before
  and after the repair, are then reported.

## Measures and success numbers

1. **Coverage.** Of the changed functions of the held-out pull requests, pooled, the share for
   which the page shows a difference, or "same on n calls" with n at least 3.
   Success: at least 50%.
2. **Planted changes.** At least 60 behaviour changes planted at head in those changed
   functions, one at a time, of several kinds, chosen at random with a fixed seed. Only a
   change on a line that some recorded call runs counts. The share that the page shows as a
   difference. Success: at least 80%. Beside it: the share of the same planted changes for
   which at least one existing test that passed before now fails.
3. **False differences.** Functions of the held-out pull requests whose code is only
   reformatted, renamed inside, or moved - planted, and those the pull requests hold
   themselves. The comparison is made by running them, without the shortcut that their syntax
   trees are equal. The share that shows a difference that is not real. Success: at most 5%.
4. **Time.** Wall time of the command for each held-out pull request on 4 cores, with the
   machine's load beside it. Success: under 10 minutes for each.

Planted kinds for measure 2: a comparison replaced, a condition negated, a constant changed,
`and` swapped with `or`, a statement removed, a returned value replaced, an argument of a call
dropped, a raise removed. A planted change is not checked for being equivalent to the
original before it counts; those found equivalent on reading the missed ones are listed, and
the main number keeps them as misses.

Each share is given with its counts and a 95% Wilson interval. Each number is given for A, B
and C alone and for the page, which joins them.

## What refutes it

Each number is met or refuted on its own. The idea as a whole is refuted when measure 1 or 2
is missed, or when the page shows no more of the planted changes than the tests catch.
Measure 3 missed means a reader cannot trust a shown difference, which also refutes the idea
as built.

## How noise is told apart, decided beforehand

The same code is run twice. What differs between two runs of the same code is noise and is
hidden in the comparison of base and head. Known run-specific text (the run's temporary
folder, the checkout's folder, object addresses) is replaced by a fixed word first. How often
this is wrong is counted both ways: noise shown as a difference (measure 3), and planted
changes that were hidden as noise.

## Deviations

- 2026-12-23: the frozen tool (8e82d00d1) crashed on #533, and so gave no result for it: a
  module of that pull request calls a changed function while it is imported, and the tool
  took that call for a replayed one. The repair leaves such calls out; it changes nothing
  where the tool did not crash. #521, #522 and #524 to #532 were measured before the repair,
  #533 and later ones after it.
- 2026-12-23: the repaired tool crashed on #545. When a function called by itself calls
  another compared one, the tool took that inner call for one of the other function's own.
  With a number no recorded call has, that ended the run; otherwise the call could be held
  against the wrong recorded input. The second repair leaves such inner calls out. #533 to
  #544 were measured before it, #545 and later ones after it. As it can change earlier
  results a little, the earlier pull requests with two or more changed functions are
  measured a second time with the last tool; the report gives both, the first one counts.
- 2026-12-23: a third crash, on #554: two threads of one process wrote their calls into the
  same line. The first repair (0c7b618f1) rested on a wrong diagnosis, a line cut off by the
  end of a process, and #554 crashed again; the second writes each call at once. Before it a
  damaged line could also be left out silently, so an earlier result can lack a call of a
  function that runs in threads. #554 and #560 are measured after it, and the changes planted
  after it are drawn from the pull requests measured before.
- 2026-12-23, before any planted or harmless result was seen: the experiment has to end at
  14:00 UTC. One change is planted in each function, not three, in an order drawn at random
  over all pull requests, until the time is used up. The existing tests a planted change is
  held against are those the tool's own search found calling the function, not every test of
  the repository. The second measurement of the earlier pull requests, #523, and planted
  changes with a search of their own are left out if no time remains.
- 2026-12-23: a planted change is compared with ten tests calling its function, as many as
  the command chooses, not twenty. One change (#536, shown) had been measured with twenty;
  that result is put aside and the change is measured again.
- 2026-12-23: the tests known to call a function can be as few as one, which flatters the
  tool. A planted change they do not catch is therefore also held against the twelve test
  files nearest to its function, run whole for at most 90 seconds.
- 2026-12-23: of the second measurement of the earlier pull requests only #527 was made, with
  3ce398666's tool, at a load of 2 (`results/again/`). #523 and the planted changes with a
  search of their own were left out.
- 2026-12-23: the first count of the nearby test files took a test file that no longer loads for
  one that catches nothing. Four changes of #551 were counted again with that repaired, all four
  as caught.
