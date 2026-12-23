# Judgement of experiments/harmless_edits at commit 072d34c25

In short: the numbers in the README are right. The headline number is not the one to tell a
reviewer. Skipping would save about 6 to 7% of the changed lines, so the stop rule is met by
the honest number. Two statements in the README are false, and the risk of using the existing
prover to skip lines is larger than the README says.

## 1. Recomputed numbers, protocol, deviations

I took the changed lines again from git with my own loader and computed every figure from the
marks and measurement files.

- The changed lines equal the records for all 50 pull requests: 10,241 Python lines (6,603
  code, 1,914 docstring, 445 comment, 1,279 blank), 4,554 other lines in 31 pull requests.
- Every number in the two result tables, the group, source, test, pooled, per-kind and
  agreement figures, and the planted and marks counts reproduces. Bootstrap ends differ by
  0.1 to 0.3 points with another seed (c: 17.9 to 26.6 instead of 26.9).
- Running `measure.py` again on a copy gave all 50 measurement files unchanged. Running
  `draw.py` again gave the same `draw.json` and `sample.json`.
- "Two large restructurings hold over half of all marked code lines": true, 52.3%.
- Pooled c without blank lines is 22.0%. The README does not give it.

The protocol was pushed before the counts. The protocol commit (151929c74) was pushed at
07:47:46, by the local reference log. The first measurement ran at 07:54:20 and the readers
started at 07:58. Before the push only the size script had run, which the protocol says.
`PROTOCOL.md`, `draw.py`, `draw.json` and `sample.json` did not change afterwards. This rests
on this machine's clock and logs.

Deviations the README lists: planted edits from 7 pull requests; one planting run thrown away;
E102 empty; 8 marks per kind instead of 5.

Deviations it does not list:

- Marks were applied with a counterpart or with all of the reader's marks, not only that mark
  (the README says this in the marks section, not under deviations).
- The source and test split is reported for c only, not for a and b.
- The "either reader" and "every reader" numbers are only in `summary.json`. Both equal 23.2%.
- The readers also marked 9 unchanged lines and 81 non-code lines, against their
  instructions. The intersection drops them. The README does not say so.

## 2. How much could a reviewer skip?

Say: **about 6 to 7% of the changed Python lines**, and only if the reader of the marks were
never wrong. The existing prover gives 0% in the median pull request.

Blank lines do not save reading. Of 1,279 blank lines, 1,228 are in a diff hunk that also
holds lines that must be read. About 970 sit between such lines and about 250 at the edge of
such a run. Only 51 are in hunks with nothing to read.

Ten pull requests, drawn with seed 20261223:

| Pull request | Blank lines | In a hunk with lines to read |
|---|---|---|
| scikit-learn 32809 | 31 of 288 lines | all 31 |
| rich 3861 | 6 of 40 | 2; the other 4 sit with harmless code |
| basstler 43 | 21 of 87 | all |
| pandas 63548 | 1 of 7 | all |
| basstler 124 | 13 of 50 | all |
| sqlfluff 7508 | 3 of 21 | all |
| basstler 243 | 3 of 32 | all |
| cram2 309 | 26 of 338 | all |
| cram2 823 | 9 of 85 | all |
| black 5161 | 5 of 48 | all |

A reviewer would save nothing by skipping those blank lines: the eye passes them while
reading the new code around them.

| Way of counting | Median (95% interval) | PRs with 20% or more |
|---|---|---|
| protocol (blank lines removed) | 23.2 (17.9 to 26.9) | 27 of 50 |
| blank lines left out of both sides | 6.9 (4.9 to 11.5) | 13 of 50 |
| blank lines kept, skippable only where a hunk has nothing to read | 5.8 (4.1 to 9.7) | 13 of 50 |
| only whole hunks with nothing to read | 2.1 (0 to 4.4) | 8 of 50 |

**By the honest number the stop rule is met**: under a fifth, with the whole interval under 20%.
By the letter of the protocol it is not met, and the interval includes 20. The README says
both. Its opening puts the letter first.

## 3. My own judgement of 80 lines

Fixed seed 7. 40 code lines every reader marked and 40 no reader marked, judged before I
looked at the marks.

- Disagreements before review: 3, all lines marked harmless that I called not harmless.
  Unmarked lines I called harmless: 0.
- After looking: aiohttp 11876, removed line 803 (`send_frame` called through an alias): the
  readers are right. celery 9799, added line 193 (`einfo = None`, never read): arguable, an
  added statement with no visible effect. poetry 11301, added line 84 (a line of an extracted
  helper): arguable, the helper also serves new behaviour.
- So none of the 80 is clearly wrong or clearly missed. I used the same definitions as the
  readers, so this checks care, not the definitions.

Several marks rest on conventions: moved and edited test lines, and renames of classes that
were also extended. About half of the marked pool comes from two pull requests.

I also searched whole blocks for missed harmless code: moved windows of 4 lines and renames
repeated three times or more. It found 34 and 32 candidate lines, mostly real behaviour
changes. Counting all of them as harmless gives 23.7% with blank lines and 6.9% without. I
found no reformatted block that was missed. Of 1,251 marked moved lines, only 19 lack an
identical line on the other side, mostly a trailing comma or a rename.

## 4. Is the draw fair?

It is reproducible and does what the protocol says, but it is not all merged work.

- Too large (over 1,500 Python lines): 10 met in the walk, 3 in basstler and 7 in cram2.
- Landed by rebase or pushed directly: left out, and the README's Limits do not say it.
  First-parent commits without a pull request number: rich 38 of 105, flask 52 of 67,
  basstler 68 of 343, poetry 109 of 513, cram2 101 of 1,119. I could not separate rebases
  from direct pushes.

The result cannot claim anything about large pull requests, rebased ones, other languages
(4,554 lines were not judged), or time saved.

The existing prover on the left-out large ones (b only; no readers, so no c). One of the 10,
cram2 42, failed because an object could not be fetched.

| Pull request | Changed lines | Free today | Prover, whole files | Prover, lines |
|---|---|---|---|---|
| basstler 105 | 1,950 | 0.0 | 0.0 | 6.4 |
| basstler 407 | 5,368 | 0.5 | 0.5 | 1.7 |
| basstler 418 | 1,635 | 1.3 | 0.0 | 3.2 |
| cram2 1066 | 2,134 | 0.3 | 0.0 | 0.0 |
| cram2 1139 | 1,933 | 0.8 | 3.6 | 4.0 |
| cram2 249 | 6,192 | 1.3 | 1.1 | 21.1 |
| cram2 458 | 1,751 | 3.7 | 0.0 | 0.1 |
| cram2 603 | 1,527 | 2.5 | 6.4 | 7.9 |
| cram2 940 | 7,954 | 14.1 | 60.9 | 60.9 |
| median of 9 | | 1.3 | 0.5 | 4.0 |
| all lines pooled | 30,444 | 4.5 | 16.8 | 21.8 |

In the sample the pooled prover figure for lines is 7.5%. So large pull requests hold more
that it can prove, but unevenly: one of them supplies most of it. That one, cram2 940, is a
change to keyword-only arguments, not a move. "Large restructurings are where harmless lines
are most common here" is not shown in general.

## 5. The planted edits

| Misses | Assumption that fails | Could it happen? |
|---|---|---|
| 9, swapped imports of one name | the order of two bindings of one name does not matter | Rare with two plain imports, which linters report. Real with two star imports, with no warning (I tried it). |
| 8, swapped registering imports | importing has no side effect | Yes: registries, plugins, the mypy example. |
| 8, definition moved | a moved definition's names mean the same in the new module | Yes, and far more widely than planted (below). |
| 1, rename leaves a use | a use on an object of unknown type is not the renamed method | Yes. It needed no helper module. |

The planted helpers ("legacy" classes, stubs returning None) are contrived. The gaps are not.
I wrote small moves by hand, with no helper trick. **The prover called every one of these
harmless, and running the code gave another result:**

| Move | Before, then after |
|---|---|
| the new module does not import a name the function uses | value, then `NameError` |
| a helper the function calls stays behind | value, then `NameError` |
| the new module defines the same name | `x`, then `y` |
| the new module imports another object of that name | `x`, then `1` |
| the function logs through the module's `logger` | logger `pkg.a`, then `pkg.b` |
| the function uses `__name__` | `pkg.a`, then `pkg.b` |
| a module constant differs | `1`, then `60` |

A plain move with no such name was called harmless and behaved the same. So the prover does not
look at the names a moved definition uses at all. A forgotten import after a move is an
ordinary mistake. This matters most because the README recommends using the prover for pull
requests that move a lot.

"25 of the 26 needed a helper module": true. The 260 edits come from about 26 patterns, so
"the reader's true miss rate is likely below 3%" does not follow from 130 edits: they are not
independent. I did not verify the stated cause of the crash (a form feed); the two crashes
themselves are in the data.

## 6. What the readers could see

I parsed all 15 reader transcripts (13 marking, 2 rival). No command left the reader's own
folder. No reader opened the prover's answer (except the rival that was meant to), another
reader's marks or the planted labels. All marking readers printed all code lines.

Limits of this: their working directory was the experiment folder, which held the labels, and
nothing stopped them from opening it. Their context held the project's instruction files; I
found no hypothesis or expected result in them. The README says five transcripts were checked;
all 15 hold.

## Which claims hold, which fall, which were not checked

**Hold**

- All table numbers, the gap table, the agreement figures and the planted counts.
- The protocol was pushed before the counts (by this machine's logs).
- The prover misses target zero: 26 of 130 planted harmful edits called harmless.
- No reader saw the prover's answer, the other marks or the labels.
- The marks: none of 80 lines I judged is clearly wrong or clearly missed.
- 34 marks gave the same test outcome.
- The rich 3861 and mypy 21357 examples, as far as the stored data shows.
- "The comparison of imports on `main` is still the same": the changes there are only in form.
- "Do not build a stronger prover to shorten reviews."

**Fall or mislead**

- "Imports are the only kind in most pull requests": false. Imports are the only kind in 16 of
  50 (16 of the 37 with any mark). They appear in 32.
- "Most are one line": false. Only about 4 of the 32 have one marked import line or fewer; the
  median is about 4.
- "None was shown to be wrong" after "14: the version does not run": wrong description. Of
  those 14, 6 cannot start, 4 do not
  compile and 4 ran and failed tests that passed before (basstler 128 one mark, basstler 185
  two, poetry 11301 one). The failures I read fit marks that depend on unmarked or real changes
  (test doubles without a new method, a broken half of an extracted loop). They neither confirm
  nor refute those marks, but those versions did run.
- 23.2% as the answer for a reviewer: it counts blank lines that save nothing. Say 6 to 7%.
  The stop rule is met by that number.
- "The reader's true miss rate is likely below 3%": not supported.
- The gap "a definition moved" is stated too narrowly: ordinary moves that break the program
  are called harmless.
- "Keep it for the pull requests that move or rename a lot": unsafe until that gap is closed.
- "Large restructurings are where harmless lines are most common here": true of the sample;
  for the left-out large ones it holds for one or two of nine.
- Limits leaves out that rebased and directly pushed work is missing.

**Not checked**

- Whether any reviewer saves time. Nobody was timed and no person marked.
- c on large pull requests; cram2 42 at all.
- The cause of the crash; the version history of the planting script.
- The test runs behind the marks check (I read stored logs and did not rerun them).
- The planted probes (I did not rerun them; my move cases are new ones).
- Failure messages of the 6 "cannot start" and 4 "does not compile" marks, one by one.
- Whether every `(#N)` in a commit subject is a pull request rather than an issue.
