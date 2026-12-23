# A pull request as named actions: result

Can a program without a language model turn a pull request into a short list such as
"rename parameter `y` to `z` in 14 places", plus the lines no action explains?

**This form does not work yet. Both bars are missed.** The plan and the bars were pushed
before anything was counted: [PROTOCOL.md](PROTOCOL.md). An independent judge confirmed the
verdict and corrected some sentences: [judge/REPORT.md](judge/REPORT.md) and
[Corrections after the judge](#corrections-after-the-judge). A two-screen report is in
[report.html](report.html).

| Bar | Needed | Found (95% interval) | Met |
|---|---|---|---|
| Changed Python lines explained, median pull request | at least 33% | **13.0%** (3.4 to 22.8) | no |
| Wrong actions among 100 drawn ones | at most 5 | **12** (7.0 to 19.8) | no |

How far the second bar is missed depends on what counts as wrong. Only 5 of the 100 say
that something happened which did not: counted so, the bar is met. The protocol also counts
a wrong statement about behaviour: 12. With false reasons counted evenly it is about 26.

**A second number: changes to existing code.** Wholly new functions and classes are 45% of
all changed lines, and no sentence can explain them. Without them on both sides the median
is 29.1% (19 to 40): closer, still under the bar.

## Numbers

70 merged pull requests, 22 public Python projects, 10,467 changed Python lines. Each pull
request counts once; blank lines are left out.

| Per pull request | Median (95% interval) | Middle half | Range |
|---|---|---|---|
| **Lines explained** | **13.0%** (3.4 to 22.8) | 0.2 to 40.0 | 0 to 100 |
| by moves, renames, imports and layout only | 0.0% (0 to 1.5) | 0 to 4.5 | 0 to 77 |
| by new or changed behaviour only | 5.9% (0.7 to 12.0) | 0 to 26.0 | 0 to 100 |
| by sentences at most half as long as their lines | 0.0% (0 to 0) | 0 to 6.7 | 0 to 100 |
| without removed definitions and files | 9.8% (3.0 to 21.0) | 0 to 34.9 | 0 to 100 |
| with blank lines counted | 11.5% (2.7 to 20.4) | 0.2 to 40.0 | 0 to 100 |
| Changed lines | 55.5 (38 to 77.5) | 17.75 to 172.5 | 1 to 1,140 |
| Hunks of the line diff | 4 (3 to 5.5) | 2 to 10 | 1 to 96 |
| Items with the list: actions plus hunks left | 4 (4 to 6.5) | 2 to 11 | 1 to 152 |
| Items for each hunk of the line diff | 1.0 (1.0 to 1.24) | 1.0 to 1.38 | 0.5 to 11 |
| Seconds, one core | 0.34 (0.21 to 0.6) | 0.1 to 1.0 | 0.02 to 81 |

- Nothing crashed. Each recorded list was replayed on the base without seeing the head, so
  an action that writes something wrong costs explained lines.
- 20 of 70 reach a third; for 18 nothing is explained. The share left is the rest of each
  number: 87% in the median.
- The list has fewer items than the line diff has hunks in 8 pull requests, more in 34. All
  together: 568 actions and 429 hunks left, against 760 hunks.
- The list is not shorter to read either: its sentences and the lines left have as many
  words as the changed lines of the diff (median ratio 1.00; shorter in 24, longer in 28).
- All lines pooled, so that large pull requests weigh more, 24.4% are explained.
- By group: basstler 18.6% (10), cram2 3.1% (10), the 20 other projects 13.9% (50).
- By size: at most 30 lines 23.5% (25), 31 to 300 lines 9.5% (33), more 11.1% (12).

**The two families.** New or changed behaviour does explain more than moves and renames in
the median, as the harmless-edits experiment suggested it must, but both are small. Of the
pooled lines, moves of definitions alone explain 758 of 2,554.

**What is left.** Mean share of a pull request's changed lines: new functions and classes in
tests 27%, changes inside existing code that is no test 18%, new functions and classes that
are no test 9%, comments and docstrings 11%, existing test code 6%. New functions are left
on purpose: a sentence cannot say what is in them.

**Behaviour.** 369 actions say *unknown* (18.0% of the pooled lines), 160 *changes
behaviour* (5.6%), 39 *keeps behaviour* (0.8%). Unknown is right but rarely helps.

## Are the actions right?

**100 drawn actions, read against the real diff** (`data/checks/action_verdicts.json`, each
with its reason). The verdicts stand as they were recorded; what the judge found beyond them
is under *Corrections after the judge*:

- 86 right; 2 more are right only if the actions before them are read first;
- 5 wrong about the change. Four are in pandas 62038, where one variable was split into two
  and the program says "rename `result` to `result1`, then use `result2` instead". One calls
  a statement removed that moved into a function;
- 7 wrong about behaviour or its reason. Four say "changes behaviour" of a new `if` that
  only skips work that did nothing; two give a false reason for a removed import; one does
  not see that two expressions give the same element.

**20 pull requests read in full** (`rename_verdicts.json`). Only 3 hold renames or moves, 9
in all: 5 named, 1 described in other words, 1 listed as uncertain, 2 missed (a method
renamed together with its body, and fields moved into a new class). Nine are too few for a
rate.

The reader of both is the maker of the program. Somebody else should check them.

**Planted edits** (`data/planted_check.json`), not looked at before the freeze:

| | Edits | Whole edit called harmless | At least one action "keeps behaviour" | Explained whole |
|---|---|---|---|---|
| harmful | 130 | **0** | 0 | 99 |
| harmless | 129 | 54 | 55 | 89 |

**This does not show that "keeps behaviour" can be trusted.** The program rarely says it: for
39 of 568 real actions, 29 of them imports of the standard library. In 35 small changes the
judge made to break it, it said so 6 times, each time falsely. And in the real data, flask
5818, it says that renaming `app` to `ctx` keeps behaviour, while the variable now holds
another object. One harmless edit that changes nothing is left out of the table.

## How it works

1. `semantic_diff/matching.py` pairs classes and functions of both versions: first by name
   and place, then by code. Two of different names need at least 80% of their words and
   signs in common and a lead of 10 points over the second best. Between 50% and that they
   are listed as *maybe* and explain nothing (10 such pairs in the sample).
2. Each kind of action in `semantic_diff/kinds/` is a class with its parameters, how it is
   recognised, how it is applied, its sentence and its judgement about behaviour. A new kind
   is a new class there; no list names them. There are 39, of which 36 occurred. *Extract
   function*, *inline function* and *move file* never did.
3. `semantic_diff/explanation.py` applies actions to the base while they bring it closer to
   the head, and drops those that save no reading.
4. `measure.py` reads the recorded actions, applies them to the base without seeing the
   head, and lets `git diff` say what is left. Applying that rest gives the head byte for
   byte in 70 of 70, which is true by construction: the rest *is* the difference. It would
   only catch a broken patch, and says nothing about the actions. Every number for lines explained rests on this replay.

Everything new must stand in the sentence of at most 160 characters. So "change body of f"
cannot exist as an action, and new functions, statements and docstrings are never explained.

### What was reused

- `packages/code-catalogue` reads the definitions of a version.
- `packages/review-triage`: its name scopes, copied here with their tests from
  `review-triage/11-split-and-samples`. Merging the whole branch gave 22 conflicts with this
  one, so its provers for moves and renames are *not* used; this program finds both itself.
- `experiments/harmless_edits`: the sample, the way of drawing and the planted edits.

### Known tools

Read for the method and its known errors:

- [RefactoringMiner 2.0](https://users.encs.concordia.ca/~nikolaos/publications/TSE_2020.pdf)
  matches statements in rounds, exact text first, and uses no thresholds. It reports 99.6%
  precision and 94% recall on Java, and that types missing from the code make signatures
  ambiguous.
- [GumTree](https://www.labri.fr/perso/xblanc/data/papers/ASE14.pdf) (parts read) matches
  equal subtrees from the top, then parents that share enough children.
- [ActRef](https://arxiv.org/pdf/2505.06553), for Python: 80% precision and 92% recall. It
  reports that tools built on GumTree take extracted functions for renames, and that the
  Python version of RefactoringMiner found nothing in its tries.

None of them was run here, so these numbers are theirs and not comparable with ours.

## Deviations from the protocol

1. **The first run on the sample was thrown away.** While it ran I broke `moves.py` with an
   edit, and 22 of the 70 pull requests crashed with a `NameError` from it. I restored the
   file and ran all 70 again from an unpacked copy of the frozen commit: no crash. The 48
   finished results of the first run are the same in both, apart from the seconds.
2. **The frozen program** is commit `ede6785533634eb18f90a8d346fcdeda3384e831`. Afterwards one
   missing import was added to `moves.py`, for a type annotation only. No result changes.
3. **A defect found after the freeze is not repaired.** An added import is sometimes placed
   after blank lines, so git shows the same lines again. 26 of the 568 actions therefore
   shorten nothing, and one pull request (ansible 84544) gets a line longer and counts as 0%.
4. *Remove statement* is a kind the protocol did not name.
5. The sizes and the lines by effect in `summary.json` were added after the result was known.

## Limits

- One draw, 1 to 10 pull requests per project, at most 1,500 changed Python lines each.
- Only Python. Other files and file modes are not explained.
- "Keeps behaviour" cannot be relied on, and "changes behaviour" is claimed too easily, above
  all for an added `if`.
- A variable split into two is called a rename.
- Functions moved into a new class count as part of a new class. Merging two functions into
  one has no action.
- Several unrelated changes on one line stay as lines, as do changed docstrings and messages.
- Each import is an action for one module, so imports are a third of all actions (192 of
  568, counting added, removed, reordered and redirected ones).
- 50 of the 70 diffs had been read line by line for an earlier experiment.
- Planted edits come from 7 projects and are smaller than real pull requests.

## Next step

No larger program. The list is not shorter than the diff, its statements about behaviour
cannot be relied on, and better matching would not change that.

At most, a small grouping of *the same edit in N places* could be tried: a rename, a replaced
name or literal, a redirected import, a repeated removal. It would claim nothing about
behaviour and leave all else as lines. The gain to expect is small. Actions that take away
two or more hunks occur in 18 of the 70 pull requests and hold 5% of the lines. Replayed
without the other actions, only 26 of those 45 apply, and 10 pull requests, 1 in 7, save
three hunks or more. pip 13246, from 24 hunks to 12 items, is one of the best, not typical.

## Corrections after the judge

The judge's report and data in [judge/](judge) are unedited; in two scripts (`env.sh`,
`fl.py`) local paths became placeholders. I ran the scripts again on the same clones, and
their numbers came out the same. The program, the counts and the recorded verdicts were not
changed.

**Accepted, and corrected above or here:**

1. *How many of the 100 are wrong.* 5 about what happened (2.2% to 11.2%), which alone meets
   the bar of 5. 12 by my count (7.0% to 19.8%). About 26 (18.4% to 35.4%) by my own rule
   applied evenly: 14 more import actions, all recorded as right, give the reason "loading
   the module may do something" for a module the file already loads. I had counted two false
   reasons of removed imports as wrong and overlooked these. Their label, *unknown*, is safe;
   the reason is false. Four of the 12 are one mistake in one pull request.
2. *"Byte for byte"* was listed as something that works. It is true by construction.
3. *"0 of 130 harmful edits called harmless"* was read as safety. The judge found 6 false
   "keeps behaviour" in 35 cases, three of them with unusual code: a removed `import json`
   that another file reads through the module, an added import that a star import passes on,
   a renamed parameter whose caller builds the keyword from two strings, a variable read
   through a frame, a signature read indirectly, and a file that prints its line numbers.
   The layout action says "keeps" without any check.
4. *flask 5818* says "Rename variable `app` to `ctx` in 12 places, keeps behaviour". The
   variable now holds the app context, not the app. With both pandas actions, at least 3 of
   the 6 "rename variable, keeps behaviour" are such false accounts.
5. *Not said before:* the lines of 50 of the 70 pull requests had been marked in the
   harmless-edits experiment before this protocol. It did not visibly help: the median is
   6.1% on those 50 and 22.5% on the 20 new ones.
6. *New definitions* hold 4,754 of 10,467 changed lines (45%); the 27% and 9% above are means
   for each pull request. Without them 29.1% (19 to 40), and 32 of 70 reach a third.
   Calling "add function X" one action would give 72.5%, but the reader still has to read
   every line, so it does not count.
7. *Matching is not the cause.* If every uncertain and every missed pair were explained, the
   median would rise to 15.6% at most. Definitions of fewer than 12 words and signs are
   never paired across places. A small function moved to a file where it behaves differently
   is shown as removed and new.
8. *Words against the diff:* median ratio 1.00, with context lines 0.98.
9. *Actions for several places* save something in 18 of 70; see *Next step*.
10. *The report page* used "places" for hunks and for edits. It now says "blocks" for hunks.
11. *The code.* `ActionInPlaces` reads a `places` field that only its subclasses declare, the
    `doubt` methods are long chains of conditions, and `summarise.py` builds its result in
    one long method. True, and left as it is, because the program stays frozen.

**Answered:**

- *29.1%* counts two pull requests that hold nothing but new definitions as fully explained.
  Without these two it is 28.2% (17 to 40). The conclusion is the same.
- *With blank lines counted* the judge has 11.4%, this page 11.5%. The judge's `changed`
  counts the empty text after the last line of each diff as a line, one too many for each
  pull request. 11.5% stands. His other numbers leave blank lines out and are not touched.
- *The planted edits do show a little:* on the harmless ones the program says "keeps" for 55
  of 129, so it is not silent there. But the harmful ones are few kinds of edit from 7
  projects, and the 35 cases show what lies outside them. The correction stands.

## Recompute

Python 3.13 and the packages of the repository (`uv sync`), from the repository's root:

```bash
export PYTHONPATH=experiments/semantic-diff:experiments/harmless_edits
E=experiments/semantic-diff
python $E/explain.py CLONES $E/data/sample.json OUT/explanations      # the actions
python $E/measure.py CLONES $E/data/sample.json $E/data/explanations OUT/measurements
python $E/summarise.py $E/data/measurements OUT/summary.json          # both tables
python $E/count_checks.py $E/data/checks OUT/counts.json              # the hand checks
python $E/check_planted.py CLONES OUT/planted_check.json              # the planted edits
python $E/draw_checks.py $E/data/explanations OUT/checks              # what was drawn
python $E/show.py CLONES $E/data/sample.json $E/data/explanations pypa__pip-13246
python -m pytest $E/tests
```

`CLONES` holds one git clone for each project, named `owner__repo`, with the history since
December 2024. `summarise.py` and `count_checks.py` need no clones. Run again at the
end with these commands, every data file came out the same, apart from the seconds.
`data/sample.json` names both commits of every pull
request, and `draw_sample.py` draws the sample again.

The code samples of the tests end in `.py.txt`, because some are broken Python on purpose.
`ruff check` reports only S101, *use of assert*, in `tests/`: the project allows it under
`packages/*/tests`, and no exception was added for this directory. It also reports 470 findings
in the judge's scripts in `judge/`. They are kept as the judge wrote them, and nothing is
silenced. `judge/env.sh` names what they need.
