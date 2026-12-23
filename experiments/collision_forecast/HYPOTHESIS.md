# Collision forecast: what is claimed before anything is built or measured

Written 2026-12-23, before any forecast was built and before any pair of pull requests was
merged to see whether it conflicts. Not edited afterwards; later remarks are dated notes at
the end.

## Problem

Several orchestrators - sessions that start other sessions - work on this repository at the
same time. Claims (issue 446) stop two of them from taking the *same* plan item. Nothing
stops them from taking two *different* items that change the same code: that shows only when
the second pull request conflicts, after the work is done.

## Hypothesis

What is written before a piece of work starts - the item's title and notes, its plan, what
earlier items changed, which files change together in git history - says well enough which
files it will change to pick work that can run side by side: most collisions disappear, and
most of the parallel work stays.

The forecast is a fixed calculation. It calls no model, and the same inputs give the same
answer.

## Words

- **Item**: one planned piece of work in a `plan.yaml` on the notes branch.
- **Work span** of a pull request: from its first own commit (author date), or its creation
  if that is earlier, until it was merged or closed, or until today when it is open.
- **Concurrent pair**: two pull requests whose work spans overlap, neither of which is
  built on the other (a stacked pair is ordered on purpose, so it is no candidate for
  running in parallel).
- **Text conflict** (the first truth): `git merge-tree` of the two heads reports a conflict.
  When one of the two took the other in later on, its newest commit that did not yet contain
  the other is used. When no such commit is left (the branch was rebased), the pair is left
  out of this truth and counted.
- **Same definition** (the second truth): the two pull requests' own changes both change one
  and the same function, method or class body in a Python file. It is computed for all
  concurrent pairs.
- **Warning**: the forecast says the pair will probably collide.
- **Precision**: of the warnings, the share that did collide.
- **Recall**: of the collisions, the share that was warned of.

## How it is measured

- Work is forecast from the last commit of the notes branch, and of `main`, made *before* its
  first own commit. The later link between an item and its pull request is used only to know
  which item the pull request was. A pull request with no item in that earlier snapshot
  cannot be forecast from what was written before it; it is left out and counted.
- Pull requests are ordered by start. The oldest 70 % tune the forecast; the newest 30 %
  test it, once. A pair belongs to the test when its later start does.
- Compared with three simple rules: never two items of one plan; never two items naming the
  same package; allow everything.
- Five workers: at each start in the test period, the pool is the ten most recently started
  forecastable pull requests that were open at that moment. Each method picks at most five
  that it expects not to collide. *Seats kept* is the number picked as a share of what
  "allow everything" picks. *Collisions left* is the number of truly conflicting pairs among
  those picked as a share of what "allow everything" leaves when it takes the five newest.
- A trial on a scratch repository runs several workers with no coordination, with claims
  only, and with claims plus forecast, and counts duplicated and collided pieces of work.

## Numbers that count as success

All on the test pull requests, for text conflicts:

1. Five workers: at least **80 %** of the seats are kept **and** at most **50 %** of the
   collisions are left.
2. Recall at least **60 %**.
3. Precision at least **40 %**, and higher than that of each simple rule.
4. No simple rule does as well on number 1: none keeps at least as many seats while leaving
   at most as many collisions.
5. In the trial, claims plus forecast has no duplicated work and at most half of the collided
   work of claims only.

## What refutes it

- Number 1 or number 4 fails: the forecast is not worth its code, whatever the rest says.
- Numbers 2 or 3 fail while 1 and 4 hold: it is useful for *choosing* work but its warnings
  should not be shown as such. Reported as partly refuted.
