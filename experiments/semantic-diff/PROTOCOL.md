# A pull request as named actions: protocol

Written and pushed before anything was counted on the measured pull requests. Later
changes are listed under *Deviations* in `README.md`, never edited in here.

## Question and bars

Can a program without a language model describe a pull request as a short list of named
actions, such as "rename parameter `y` to `z` in 14 places", so that a reviewer reads
less?

The bars, fixed by the people who asked for the experiment. The form **does not work yet**
if either is missed:

1. in the median pull request, actions explain at least a third of the changed Python
   lines;
2. at most 5 of 100 randomly drawn actions are wrong.

## Sample

70 merged pull requests from 22 public Python projects, in `data/sample.json`:

- the 50 of the harmless-edits experiment, unchanged (10 from `KAOS-public/basstler`, 10
  from `cram2/cognitive_robot_abstract_machine`, 2 from each of 15 projects);
- 1 more from each of those 15, and 1 each from pip, requests, networkx, sphinx and
  tornado, drawn by `draw_sample.py` with seed `20261224` and the same window, size limit
  (1500 changed Python lines) and exclusions.

The program is built and tuned only on 22 other pull requests, one from each project
(`data/development_sample.json`, same draw). No diff of the measured sample is read
before the program is frozen. The commit it is frozen at is named in `README.md`. If a
crash forces a repair afterwards, both the numbers before and after it are reported.

## What is counted

**A changed line** is a line `git diff --find-renames` adds or removes in a `.py` or
`.pyi` file. A modified line is two lines. Lines holding only white space are left out of
every main number, because hiding them saves nothing; the numbers with them are given too.
Files that are not Python are counted apart and never explained.

**Explained.** The program writes its actions as JSON. A separate step reads that JSON,
takes the base commit's files from git and applies the actions one after the other,
without seeing the head. What `git diff` still shows between the result and the head is
the unexplained rest. Explained lines are the changed lines minus the lines of the rest.
Applying the actions and then the rest must give the head byte for byte; a pull request
where it does not counts as 0% explained and as a failure.

**What may count as an action.** Everything new an action writes into the code must stand
in the one sentence the reviewer sees, except where a line is wrapped and in which place
of the file something stands. The sentence is at most 160 characters. So a new function
is never explained: it is listed as "new function g, 12 lines to read" and its lines stay
in the rest. The same holds for a rewritten body, a new statement and a changed
docstring.

**The two families, measured apart.** Each kind of action belongs to one:

- *reorganising*: moves, renames, imports, extracted and inlined functions, line wrapping;
- *new or changed behaviour*: defaults, values, parameters, fields, arguments,
  decorators, bases, annotations, expressions replaced, code wrapped in a block, copies of
  existing code with named differences, removed definitions.

**A stricter number** is given beside the main one: only actions whose sentence has at
most half as many characters as the lines it explains. It answers the objection that
"add field `x: int = 0`" only says the line again. A second one leaves out removed
definitions and files.

**Items.** What a reviewer has to look at: the actions plus the hunks of the rest,
compared with the hunks of the line diff, both with git's three lines of context.

**Time and crashes.** Seconds per pull request on one core, without fetching. Every
exception is listed with the pull request; it counts as 0% explained.

## Uncertain matches

A definition matched to another one only by similarity, below the level the program calls
certain, is listed as "maybe" and explains nothing.

## Are the actions right?

1. **100 actions**, drawn by `draw_checks.py` with seed `20261224`: a pull request is
   drawn, then one of its actions, without repeating an action. Each is read against the
   real diff. Wrong means: what it says did not happen, a better account is evident (such
   as "removed and added" for two definitions that have nothing to do with each other), a
   number in it is wrong, or its statement about behaviour is wrong.
2. **Missed renames and moves**: 20 pull requests, drawn with the same seed, whose diffs
   are read in full. Every rename or move of a file, class, function, parameter or
   variable that the list does not name is noted.
3. **Planted harmful edits**: the 130 of the harmless-edits experiment, not looked at
   before the program is frozen. An edit whose actions are all called behaviour-keeping,
   with nothing left over, is a miss. Target: zero. The 129 harmless ones are run too, to
   show how often the program says nothing useful.

The person checking 1 and 2 is the maker of the program, which is a weakness; every
verdict is written down with its reason so that somebody else can check it.

## Statistics

Every pull request counts once. Median, quartiles, range, and a 95% interval for the
median from 10,000 bootstrap draws within the three groups (basstler, cram2, the 20
others), seed `20261224`. Results are also given for each group.
