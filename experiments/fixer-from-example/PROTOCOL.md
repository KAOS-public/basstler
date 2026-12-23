# Protocol: a fixer from an example

Written and pushed before anything was built. The numbers below are never changed
afterwards; what was done differently is listed under *Deviations* at the end.

## The problem

basstler keeps its standards with checkers and automatic fixers. Only six rules have a
fixer, because each is a few hundred lines written by hand. So most corrections a reviewer
asks for are made by hand again and again.

## The hypothesis

One to three corrections shown as a file before and the same file after are enough to
derive the fixer: a readable rule with the pattern to find, what may vary in it, and the
rewrite. That rule then changes the same places of the whole repository the hand-written
fixer changes.

## Two ways to learn a rule

- **A, by program alone.** Compare the syntax trees of before and after, cut out the
  smallest expressions that differ, and turn what both sides share into holes. Several
  examples are generalised to what they have in common (anti-unification: the most specific
  pattern that covers them all). Bias, fixed now: attribute names, called names and keyword
  names are never holes; a value the rewrite only passes on may be anything; a value the
  rewrite drops or a value that stands in only one side is kept as written; a list of
  arguments gets a hole for *any number* only when two examples differ in length.
- **B, by a language model.** A fresh model run without any tool, in an empty folder, gets
  the text of the examples, the general description of the form a rule is written in, and
  nothing else: not the checker's name, not the hand-written fixer, not the repository. Its
  rule is run on those examples; what failed is given back to it, at most three times.

Both are checked the same way: the rule turns each before into its after (the same syntax
tree and the same comments), leaves each after alone, and is run on the whole repository.
A rule's *own check* on the repository is static: every changed file parses, a second run
finds nothing more, no name is left undefined, nothing the rule imports is missing, and
every place the rule cannot decide is refused and listed.

## Part one: against the six hand-written fixers

- **Examples**: the folders in `test_support/basstler_testing/dataset/rule-fixes/<checker>/`,
  in alphabetical order. The first one, the first two, the first three, and all.
- **Repository**: `de82ea252`, the first parent of pull request #485's merge, and
  `583a2f44`, the parent of the commit (`bd7048e6`) that first moved the repository to
  UTF-8 and a located bash, because at the first one some fixers have fewer than ten places
  left. Every `.py` file but the examples themselves.
- **A place** is one change a rule makes. Each is applied alone to its file; two places
  agree when the resulting syntax trees are equal and the same imports are asked for.
- **Precision** is the share of the learned rule's places that agree with one of the
  hand-written fixer's; **recall** is the share of the hand-written fixer's places that
  agree with one of the learned rule's. Both over the two trees together, the same statement
  in the same file of both trees counted once. 95% intervals are Wilson intervals.
- Counted before writing this, with the hand-written fixers (`de82ea252` / `583a2f44`):
  text files 383 / 384, path text 34 / 32, locale encoding 27 / 429, tree removal 5 / 14,
  bash by name 3 / 12, file URLs 1 / 2. The last ones are few: their percentages say little.
- **Deciding case**: the rule learned from the first three examples, or from all where there
  are fewer. For B, which can answer differently each time, three independent runs, and the
  middle one by F1 decides. Smaller numbers of examples are reported beside it.
- **Order of work that keeps this honest**: the author of A has read the six fixers and
  their examples. So A is finished, tested and committed (its *freeze*) before it is run on
  the two trees; what is changed afterwards is reported as a later version and decides
  nothing. The wording given to B is committed before its first run in the same way.

## Part two: corrections nobody turned into a rule

- **Where from**: each commit that is not a merge, of the merged pull requests #498 to #520.
  Only commits are read, never review comments.
- **A group** is the same small rewrite (at most 40 syntax nodes a side) made three times or
  more, where "the same" is that way A, given each edit alone, writes the same pattern and
  rewrite. Left out: plain renames (one dotted name for another, nothing else) and what the
  six fixers already do.
- **Learned from** the group's first two edits, in the order of the commits. **Later edits**
  are the group's others in #498 to #520 and every one in #521 to #560. Reported: how many
  of them the rule would have made, exactly, from the file as it was before that commit.
  The groups are formed by way A's own pattern, so this number is kind to it; said again in
  the report.
- **Proposed rules**: groups that still match on main today (`f5622eafe`), with the places.
- **The blind reader**: a fresh model run without tools gets, for each proposed rule, ten of
  its places drawn with a fixed seed from main (filled up from the tree before the group's
  first commit when main has fewer), each as code before and after, and the project's written
  rules, and says of each whether it would accept the change in a review. Mixed in are three
  places with a deliberately wrong rewrite, to see that the reader does not accept
  everything. Three readers; a place is accepted when two accept it. A rule with fewer than
  ten places cannot meet the number.

## Success, fixed now

1. For at least 4 of the 6 hand-written fixers, some way learns from at most three examples
   a rule with at least 95% precision and at least 80% recall against the hand-written fixer.
2. No learned rule leaves a file that does not parse, or a suite that then fails, without
   its own check reporting it. (The suite is run at `de82ea252`, before and after.)
3. At least 3 rules from the second part are accepted by the blind reader in at least 8 of
   10 places each.

## What would refute it

Fewer than 4 fixers reached; one unreported broken file or failing suite; fewer than 3 rules
accepted. Each is reported as met or refuted on its own, and per fixer. A refuted number is
a result, not a reason to change the way it was measured.

## Deviations

None of the success numbers was changed. What was done differently or decided on the way:

- **Way A after its freeze.** Five faults showed on real files (text over several lines, an
  unpacked `*items`, lost brackets of a tuple, code spilling over lines, arguments dropped
  from a call). They were fixed from `eff105de2` on, each with a test. Part one runs the
  frozen A of `e984c84a4` only. Part two uses the later A.
- **Path text has 48 places at `de82ea252`, not 34.** The hand-written fixer looks imports
  up in the installed package; the comparison looks them up in the tree it is run on.
- **Way B with one, two or all examples** was run once, not three times; those runs decide
  nothing.
- **The same commit content twice** (a commit applied again on another branch) counts once,
  and a call whose only change is the name called counts as a plain rename.
- **Not searched**: `dataset/rule-fixes` and `dataset/code-learning` (the examples) and
  `experiments`.
- **Wrong places shown to the readers** come from `harness/decoys.json` where a rule always
  writes the same code; that file was written before the first reader ran.
- **Rules with fewer than ten places** in all were read too, for information. As fixed above
  they cannot meet the number.
- **The suite after a rule** was not run in full for every rule, as the whole suite takes about an hour
  here. The report lists which suites were run for which rule. A test that failed was run again on the
  tree without the change. The six hand-written fixers were applied the same way, to compare.
