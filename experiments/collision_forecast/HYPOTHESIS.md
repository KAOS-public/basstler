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

## Dated notes

**2026-12-23, after looking at the older 70 % only, before the test was run.**

- 147 of the 450 pull requests have an item written before they started; 103 of them tune,
  44 test. No number of the test pull requests has been looked at.
- Two overlapping pull requests for one and the same item are left out as well: claims are
  what keeps those apart.
- A text conflict of two heads can come from a third pull request: one head took it in, the
  other did not. A stricter count is therefore reported *beside* the first truth, never in
  its place: files that conflict although neither head conflicts with what the other was
  built on ("by the pair alone"). A conflicting file also has to be changed by both.
- On the older pull requests the forecast from descriptions alone orders the pairs hardly
  better than chance, whatever the weights, and so do models fitted to them. The test is run
  all the same, with the setting that does best on the older ones.
- One more variant is measured beside the promised one, with the same numbers as target:
  *with branches*. Work that already runs has a branch, so what its own commits had changed
  by the moment the later work starts is known and need not be forecast. Only the later work
  is forecast from its description. It is reported apart, because the hypothesis above speaks
  of descriptions only.
- One more way to count, for all methods: *one at a time*. At each start the work meets the
  four most recently started pull requests that are still open. A method may let it start or
  make it wait. Seats kept is the share of starts it lets go; collisions left is the share of
  the conflicts with those four that the let-go starts still have.

**2026-12-23, second note, still before the test was run.**

- The chosen settings (`data/settings.json`) already miss number 1 on the pull requests they
  were chosen on: 81 % of the seats kept, 68 % of the collisions left.
- Choosing less work leaves fewer collisions even when the choice is blind. A *blind* method
  is therefore measured too: it warns of the same share of the pairs as the forecast, drawn at
  random, averaged over 20 draws. It says how much of a result is the forecast's own.

**2026-12-23, after the test and its review.**

- The text conflicts reported are not the first truth as defined above. Git cannot merge the
  two heads of 795 of the 952 test pairs (84 %). The reported 411 are narrower: both pull
  requests also had to change a file with the *name* of a conflicting one.
- The first note asked for a conflicting file that both changed. The script compares file
  names, not paths, so 138 of the 411 pairs share no changed path, and 60 share none even when
  renames are followed. In 230 pairs both changed the very path that conflicts.
- The forecast leaves 82 to 111 % of the collisions under each of these counts, so number 1
  fails whichever is used. `REPORT.md` lists them.
