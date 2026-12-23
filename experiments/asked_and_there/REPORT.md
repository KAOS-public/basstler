# Asked and there

**Nearly everything called done is there.** Of 55 done items that could be decided, 52 hold. The
three that do not come from two faults, and one is serious: in a cloud session, on a fork that has
the upstream-reviews Action, a stack pass crashes.

## Problem and idea

> always we find things that we want ... that aren't there

A plan calls an item *done* when its pull request merged; nobody looks whether it can be used. So 60
of the 143 done items were drawn at random and used on `main` as their user would: thirty to settle
the method, thirty to count. `there.html` shows what is not there, and how to try what is.

## Result

| Claim, committed before the first try | Found | |
|---|---|---|
| (a) At least 15% of the counted half does not hold | 3 of 27, 11% (4% to 28%); both halves 3 of 55, 5% | open |
| (b) A second reader agrees in 17 of 20 cases | 16 | refuted, by one |
| (c) At most four causes explain 70% of the failures | two faults are too few to tell | not decided |

Verdicts depend on how a promise is read, so the shares are soft: four first failures were none once
the items' notes were read. A fresh agent given only the titles found none of the three. Item 54 is
being looked at again.

Issues 446, 447, 448, 452, 463 and 475 are not there; 446 and part of 463 wait in open pull requests.

## What is broken

1. **The crash.** `time.sleep(seconds=...)` came in with one mechanical change (00036db80) and is in
   every release from 7.0.0 to 7.0.20, about one day. It stops prepare, run-report, restack, push,
   promote, checks and board, and `/upstream-reviews` asking for a fresh copy. It spares your own
   computer, a fork without the Action, a project without an upstream, and fast-forward.
   Repaired on `experiment/action-wait-sleep`, waiting for you; #664 repairs other things.
2. **A plan with unindented lists** cannot be saved over an indented one, or the other way round.
   Repaired on `experiment/plan-save-list-indent`.
3. `code-rules check` and `fix` pass over a variable that holds a path; #611 helps only for `file://`.
4. One commit whose checks stay unreadable, after one try and three retries, stops the site build.
5. Two texts describe what was before; `data/findings.yaml` names them, with a check for each fault.

## Yours to decide

The stack pass, saving a plan, publishing the site and upstream reviews are not in `basstler`, and a
copied command does not pick the model. Both were decided so.

## Not done

Commands ran against a stand-in for GitHub; 83 items were not tried.

## Recommendation

1. Land both repairs as patches, then patches for 3 and 5.
2. Keep the next crash out: a stand-in in a test must refuse what the real function refuses, or a
   type checker runs in CI. Pyright found both crash lines in 24 seconds, with false alarms to be
   silenced first.
3. Build nothing that tracks "done"; (a) is open.
