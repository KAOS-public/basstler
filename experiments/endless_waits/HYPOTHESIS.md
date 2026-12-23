# Endless waits: what is claimed before anything is measured

Written 2026-12-23, before any tool was built and any result was seen. The text below
this line is not edited afterwards; anything learned later is a dated note at the end.

## Problem

About 510 plan items of basstler are open and about a quarter of them wait, directly or
through others, on one pull request nobody has reviewed. Nobody sees which waits end by
themselves, which wait on something nobody works on, and which were never necessary.

## Words used

- **Item**: one planned pull request, written in a `plan.yaml` on the branch
  `claude/personal-notes`. **Open** means it has not landed and is not deferred.
- **Dependency**: an entry of an item's `depends_on`. It **holds** the item while what it
  names has not landed. (basstler already lets an item start on a dependency whose pull
  request is open and ready to build on; the tool reuses that rule, and the report gives
  both numbers.)
- **End of a wait**: follow holding dependencies until something that holds the item but
  is itself held by nothing. One item can have several ends.
- **Kinds of end**: being built (open draft pull request with a commit in the last 7
  days); stalled (open draft, no commit for more than 7 days); waiting for the user's
  review (open, not a draft); waiting for a decision (the item's text or a handover asks
  one); not started and startable; deferred; a circle; missing (an unknown item, a pull
  request closed without merging, a deleted branch).
- **Nobody works on it**: stalled, not started, deferred, a circle or missing.
- **Later / earlier**: the item that declares the dependency, and the item it names.

## Hypotheses, with the number that decides each

- **H1 - many waits end in nothing.** At least 20% of the held open items have at least
  one end nobody works on. *Refuted* below 20%.
- **H2 - few ends hold most.** The 5 ends that hold the most items together hold at least
  50% of all held items. *Refuted* below 50%.
- **H3 - many dependencies were not needed.** Of the declared dependencies whose two
  pull requests both merged in KAOS-public/basstler, at least 30% were not used by the
  later one's code. *Refuted* below 30%.
- **H4 - the check can be trusted.** On a random sample of 20 such pairs (seed 20261223)
  read by hand, the check is wrong in at most 4. *Refuted* at 5 or more: then H3's number
  is reported as unproven whatever it is.
- **H5 - a declared dependency says something.** Pairs of merged pull requests drawn at
  random, with no declared dependency, are "used" clearly less often than declared pairs:
  at least 20 percentage points less. *Refuted* otherwise: then the check mostly measures
  that everything touches everything.
- **H6 - it can be predicted.** From what the manifest said before the later item
  started, a simple rule picks unnecessary dependencies with precision of at least 70%
  and recall of at least 30%, on the newer half of the pairs after choosing the rule on
  the older half, and its precision is at least 10 points above the share of unnecessary
  dependencies. *Refuted* otherwise: then the command shows no such guess as a fact.
- **H7 - waits on the unstarted last longest.** In the plan history, the median wait on
  an item that was not started when the wait began is at least twice the median wait on
  one that already had a pull request. *Refuted* below twice.

## How "used" is measured (H3)

From git alone, on the merge of each pull request compared with its first parent, so that
only what it brought to its base is counted. The later pull request **used** the earlier
one when any of these holds:

1. **Name**: a line it adds names a Python definition (module, class, function, method,
   module-level constant) that the earlier one introduced.
2. **Definition**: it changes the body of a definition the earlier one introduced or
   changed.
3. **Line**: it changes or removes a line the earlier one wrote.

A pair where only the same *file* was touched, or the later one names a file the earlier
one added, is reported on its own as **weak** and counts as not used only in the second,
looser number. The number that decides H3 is the strict one: no name, no definition, no
line **and** no weak sign.

What this cannot see: behaviour relied on without naming it, a changed function that is
called by an unchanged line, a use through a third item, a decision the earlier item
settled, an order chosen to avoid merge conflicts, and non-Python meaning beyond lines
and paths.

## Measures that are reported whatever they are

Items open and held, ends by kind, items freed by each end, pairs measured and pairs that
could not be (with why), the sample with a verdict for each pair, and items belonging to
other repositories (counted, never shown).

## What would make the whole idea fail

H1 and H3 both refuted: the waits are then real and already watched, and the way to
shorten them is reviewing, not graph work.

---

## Dated notes

**2026-12-23, before any wait was followed.** The definition of "stalled" above misreads a
rule of the repository found while reading its code (`Item.needs_review` in
`packages/plan`): every pull request stays a draft until its author has reviewed it. A
draft is therefore not a sign of unfinished work. Both numbers will be reported:

- *as committed*: any draft with no commit for more than 7 days is stalled;
- *corrected*: such a draft waits for the user's review unless its checks fail or it is
  labelled as conflicting, which leaves it stalled.

H1 is decided by the corrected number, which is the harder one to pass.

**2026-12-23, after the first run.** The end holding the most, pull request 486, came out
as "being built" because it had a commit of the day before, while its plan says "Next:
review". The tool now calls a draft whose checks pass "waiting for your review" however
recent its last commit, and "being built" only while its checks have not passed. Neither
kind counts as "nobody works on it", so no hypothesis changes by this.

**2026-12-23, after a review of the report.** The definitions below changed; every number
was read again at 10:03 UTC.

- *Conflicts* come from merging the two branches with git, no longer from the
  `needs-resolution` label, which was stale. A quiet draft that conflicts is stalled. The
  corrected and the committed definition of "stalled" now give the same number for H1.
- *H1* mixes two things: ends that are only next in the backlog, and ends that were begun or
  planned and then stopped (stalled, deferred, a circle, missing). The share of held items
  with an end that stopped is reported beside H1; the threshold stays on H1 as written.
- *Items freed by each end*, promised under "Measures that are reported whatever they are",
  was left out of the first report. An item is freed by an end when it has nothing left to
  wait for once that end lands, not even an answer. The ends are ranked by it, then by how
  many they hold.
- *Could be begun* replaces "startable on a branch left for review": a held item that nobody
  began and no question holds, everything it waits on being finished work on a branch. The
  report says whether each branch merges cleanly into the default branch.
- *Waiting for review* is counted against `awaiting_review_limit` of the owner's
  `_priorities.yaml`. The count includes drafts left for their author's own review, which
  the hub's own count does not.
- *H3* left out eight declared dependencies, seven pairs, that the plans dropped before the
  earlier pull request merged. They are now measured and reported beside the 48; the
  committed text did not exclude them.
- *H5* compared with pairs drawn from the whole history, which are further apart than
  declared ones. A second draw, of 40 undeclared pairs merged within 1.5 days of each other,
  is reported beside it.
- *H6* is reported as "not enough data", not as refuted: its rule made 2 guesses, on 25
  pairs of which 0 (strict) or 3 (looser) were unused.
- *H7* is reported by the median that counts unfinished waits for as long as they were seen,
  because the waits that ended are the short ones.
