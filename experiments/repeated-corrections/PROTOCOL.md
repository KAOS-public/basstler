# Do small code corrections repeat from one pull request to later ones?

Written and pushed before anything was counted. Later changes are listed under *Deviations*.

## Question

An earlier experiment learned automatic fixers from one correction. Nothing showed that a rule
learned in one pull request helps a later one. This count says how often it could help at most.

## The three fixed numbers

1. At least 10% of the corrections of kind S in the last 100 merged pull requests that change Python
   have a shape seen in an earlier pull request (strict).
2. Of the 30 shapes that repeat across the most pull requests (strict), at least 10 are ones where a
   rule would be right to make the change: the new form is better in nearly every place, not just
   different here. Two fresh agents judge each from its examples without knowing the question or each
   other's answer; both must say yes. How often they agree is reported.
3. Of those, at least 5 are not already covered by a checker or fixer that existed on main when the
   later pull request was made (`basstler code-rules check`, ruff's configured rules,
   `basstler code-rules fix`).

All three met: building fixers by a language model from such corrections is worth an experiment, and
the shapes are listed with their pull requests as its sample. Number 1 or 2 missed: the idea of fixers
learned from corrections is closed for this repository. The measured value decides; when its 95%
interval holds the limit, the report says that the answer is uncertain.

## Which commits

- Pull requests: the first-parent merges of `origin/main` at `91e7c74b5` named
  "Merge pull request #N". Their order on main is the order of merging. A pull request is known by its
  merge commit, because the numbers started again when the repository moved.
- A pull request's commits: `merge^1..merge^2` without merge commits. A commit that carries the same
  change as an earlier counted one (equal `git patch-id --stable`) is left out, so a rebased copy is
  not a repeat.
- "The last 100 that change Python": the last 100 whose merge changes at least one Python file that is
  not left out below.
- Files left out: any path with a folder named `experiments`, and `test_support/basstler_testing/dataset`,
  whose samples break rules on purpose. A file is compared with the file of its old name when git sees a
  rename. Python files only.

## What a correction is

The two versions of a file are parsed. Equal statements are matched in order; in each stretch between
them, statements of the same type are paired in order when they are the same definition or their texts
are at least 50% alike (`difflib` ratio). Two paired statements are compared from the outside in, as long
as both sides have the same kind of node with the same number of children. Where they stop agreeing, the
*smallest expression that holds the difference* is one correction: old expression, new expression. Several
separate differences in one statement are several corrections.

- A difference that no expression holds (another parameter, another name of a function, a statement added,
  taken away or replaced by one of another type) is not a correction.
- *Small*: neither side has more than 30 syntax tree nodes, contexts and operators not counted.
- A change of a number, `True`, `False` or `None` into another such value says nothing alone, so the
  expression around it is taken, when there is one.
- Imports, comments, docstrings and every other text standing as a statement are left out. Formatting
  cannot be seen in a syntax tree.

**Kind S**: at least one line of the old expression that the commit takes away was added by an earlier
commit of the same pull request. **Kind M**: every other correction. `git blame -w -M -C` at the
commit's parent says who added a line, so code only moved keeps its first author.

## What a shape is

The pair of old and new expression with holes. The same thing gets the same hole on both sides, numbered
in order of appearance.

- **Strict** (decides): a hole for each variable name and each literal that appears unchanged on both
  sides. A name that is called (`len` in `len(x)`) is a function, not a variable, and stays, and so does
  every name after a dot.
- **Loose**: also a hole for what stands before a dot, whatever it is, and for the name of a called
  function or method, when it appears unchanged on both sides.
- **Widest** (only a bound, decides nothing): every largest sub-expression that appears unchanged on both
  sides is a hole.

A *repeat* is a correction whose shape occurs in a pull request merged earlier, of either kind.

**Mass rewrites**: a commit that makes the same strict shape in more than 20 places is left out whole and
reported apart. How number 1 changes when it is kept is reported too.

## How the numbers are computed

1. Share of repeats among the corrections of kind S. Interval: 10,000 redraws of the 100 pull requests
   (percentile bootstrap, seed 20261225), because corrections of one pull request are not independent.
2. Shapes ordered by the number of pull requests they occur in (all merged pull requests, both kinds),
   then by number of corrections, then by text. Each judge sees up to five examples per shape, from
   different pull requests drawn with the seed: the old and the new statement with the changed expression
   named. The judges get the 30 in different orders and `judge_instructions.md`, nothing else. Interval:
   Wilson.
3. For each shape with two yes: every later correction (not of its first pull request) is looked up in the
   old file with ruff under the configuration, and with the checkers, of the merge base of that pull
   request with main. The shape is covered when at least half of these places are reported for that
   reason. Interval: Wilson.

**Ceiling**: the corrections of kind S per pull request that are repeats, in the last 100: middle value and
total, for strict, loose and widest. A perfect set of learned rules saves no more than that.

## Controls, before a count is believed

- A scratch repository with three planted corrections: one repeating with other variable names, one that
  looks alike but is another shape, one in a mass commit. The script must report exactly the first.
- 30 random corrections (seed 20261225, both kinds) read by eye, each put in one class: (a) the same job in
  a better or repaired form, (b) it follows from another change, such as a rename, a move or a new
  behaviour, (c) two statements paired by accident. Only (a) is really a correction.

## Deviations

- Before counting, two gaps were closed. When a commit takes no line of the old expression away (a line
  added inside a call), all lines of the expression decide between S and M. A rebased copy is recognised by
  its changes to Python files alone.
- The control plants four pull requests: the source of the repeating shape and the three planted ones.
- The tool that starts fresh agents was not available. Each judge is a fresh run of a language model from
  the command line instead, without tools, settings or files (`judge.sh`). It saw the pattern above the
  whole statements; the changed expression was not marked inside them.
- After the counting the scripts were shortened. They were run again: the corrections and counts are the
  same to the byte.
