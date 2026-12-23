# Judgement of `experiments/explicit-intent` at 29fd84cd

The arithmetic holds. "No gain shown" holds only as "cannot tell". Two statements about the goals are false, and
step 2 and the alarm test are weaker than they read.

## 1. Numbers and protocol

`recompute.py` reproduces every number in the two tables, the intervals, the program-alone and statement figures, the
alarm counts and the costs from the raw data. `step2/make_findings.py`, run on a copy, reproduces `findings.json`.
Not reproducible from the data: "time to check" (minutes), and that the protocol was pushed before the first counted
run (run files carry no timestamps; only commit dates agree).

Deviations from `PROTOCOL.md`, and things the README leaves out (all commit times 2026-12-23 UTC; protocol 08:27):

| What | When |
|---|---|
| "none used in a pilot" is false: `basstler-w7`, `basstler-w37`, `pypdf-w0`, `pypdf-w25` come from the same change and known function as pilot goals `basstler-7`, `basstler-37`, `pypdf-0`, `pypdf-25`, with near-identical needs. The program's ranking was tuned on pilot goals. | wrong when written |
| `pypdf-32` is counted as "new: called nothing of the project", but its original imports project functions and all 12 versions were graded right reuse. It belongs with the reuse goals (46 and 10, not 45 and 11). | wrong when written |
| `check_isolation.py`, `check_grades.py` and `count_staleness.py` were added after the protocol; `check_isolation.py` was then changed to skip refused steps and a run's own tool results. | 08:44 to 09:00 |
| Paths were replaced in some judgement files after the protocol. No goal, prompt, statement or measure changed. | 08:53 |
| The protocol promises "how often the help was used" and steps. The README reports neither (B opened `STATEMENTS/` and C asked in every run). | at the report |
| C's lower correctness against plain search (-4.4, interval -10 to 0) is not given, only C against B. Single-setting repeated lines (13.8, 3.8, 4.9 for A, B, C) are not given. | at the report |

## 2. Grading

30 versions drawn with a fixed seed (`draw.py`), graded before unblinding (`my-grades.json`, `agreement.py`):
agreement on reuse 29 of 30, on correct 27 of 30. Not fully blind: I had seen per-goal counts for some goals, and the
grades of `pypdf-w13`.

All 30 were run (`run_pypdf.py`, `run_basstler.py`, `layout_check.py`). All 15 basstler versions
behave as asked. In pypdf one has a real bug the grader named (`pypdf-w11`, `EI Q` at the end of a stream raises), one
a minor edge (an oversized colour table raises), and the rest pass my cases. The layout function (`pypdf-w13`) could
not be decided by running it: there is no sound reference on real pages.

The grading is mostly sound. The goals are not:

- `pypdf-w13`: the snapshot already held the whole function (`recurs_to_target_op`, 95% like the original), and it is
  not listed as known. All 12 versions rewrote 154 to 201 lines; all were graded "right" with nothing duplicated. The
  goal asks for the later, fixed behaviour, so the old function needed changes, but 0 repeated lines is not credible.
- `pypdf-w0` and `pypdf-w25`: `AlgV4.compute_O_value` and `AlgV5.compute_Perms_value` already did the whole job
  (`whole_copies.py`). `w0` lists only `rc4_encrypt`.
- `pypdf-w0` correctness is backwards: versions calling the existing code are marked incorrect because the installed
  cryptography backend rejects 6 and 9 byte keys (verified); rebuilds that import the pure-Python fallback are marked
  correct. The listed known function has the same limit. This is part of C's lower correctness.
- `basstler-w24`: the goal text says headings only, the real code measures the whole entry.

## 3. "No measurable gain"

**The true claim is "cannot tell"**, not "no gain" (`sensitivity.py`, `extra.py`).

- Only 10 of the 45 goals differ between arms in the main setting; 31 were right in every run of every arm.
- The ceiling over A is 23 points. With 8 tasks, 80% power needs an arm to remove about half of A's failures, about
  +11 points (smoothed goal chances). Taking A's observed chances literally, which flatters the design, about +7.
  The observed +4.4 would have been found between a quarter and 60% of the time.
- B minus A sits on the edge: the exact chance of a resampled difference below zero is 2.1%, of exactly zero 2.5%.
  Drawing goals instead of tasks gives 0.7 to 8.9, which would have passed; C minus B then gives -4.4 to 8.9. A sign
  test over tasks gives p = 0.25, 0.50 and 0.16 (C minus A). The verdict depends on a choice of resampling unit.
- C minus A (+5.9) is not robust: it reverses one at a time, and loses "above zero" without the three goals the snapshot
  already solved (-0.7 to 11.1) or without the four pilot-change goals (-1.0 to 10.8). B minus A stays about +3 to +4,
  its interval including zero. No conclusion turns into a gain.
- Goals where the real author missed the function (5): right reuse of 15 is A 9, B 9, C 10; one at a time 3, 3, 2 of
  5. C's whole difference is one goal won (`m440-0`, 3 against 0) and one partly lost (`m413-0`, 2 against 3). Nothing
  can be said.

## 4. Rebuilds

All 8 checked against the code at the parent commit (`rebuild_show.py`):

| Pull request | My verdict |
|---|---|
| icalendar-1472 | holds (`q_split` with one split) |
| packaging-1267 | holds, both functions |
| packaging-1473 | holds, 4 lines |
| icalendar-2057 | holds in part: `__eq__` has the comparison but not the `EMAIL` parameter, so not "whole" |
| basstler-413 | weak: the existing method raises on an unreadable remote, the new one keeps the ref; no small reuse |
| icalendar-1615 | weak: a 3-line pop and add in a setter that replaces the factory's |
| pypdf-4138 | weak: a sibling of the same shape for another key; step 2's own refuting rule rejects "only a generic idiom" |
| sqlfluff-9606 | duplication is real but misplaced: `parse_lazy` copies `RustParser.parse` in the same class, loops included |

So "4 in another file and nothing shows the author knew" falls: sqlfluff-9606 is not one of them, which leaves at most
3 (2 without basstler-413). "8 of 50" is defensible only with a generous reading; 4 are solid.

15 of the other 42, drawn with a fixed seed (`draw_others.py`, line and name overlap plus reading): no clear miss. One
inconsistency: sqlfluff-7983 repeats `MatchResult.apply` almost line for line, both passes found it, and it was refuted
as a deliberate fast path, while the fast-path copy in sqlfluff-9606 counts. A fault in the sampler: a renamed file
counts all its functions as added (icalendar-1882, 44 functions, mostly moved). My search would miss a rebuild that
shares neither lines nor names.

## 5. Alarm test

- **Selection**: redrawn from the same seed, the 20 functions match (`alarm.py`). The draw ignored check status; 5 of
  20 were unjudgeable. The writer saw purpose and outcome sentences, not conditions or status, and had no tools.
- **But the changes are aimed at the statement.** The writer was told to falsify a stated sentence, which is what the
  check tests and the project's tests were never aimed at. 11 against 9 is no comparison of detectors in general.
- **The 4 caught only by the check**: `dependents_of` includes itself, the report file name changes, and
  `remove_from_tree` keeps `/Parent` are real changes a developer would want to hear of (the first also rewrites its
  docstring to say so, so it is a declared change). `suggest_correction` only rewords an error message: an alarm on it
  is noise or at best a stale-documentation notice. So 3 solid, 1 marginal.
- One of the 7 "noticed by neither" changes no public behaviour: `roman_num` yields the same pieces split differently
  and the caller joins them.
- **Type checker**: mypy notices 0 of 20 (`alarm_types.py`).
- **A model reading the diff**: not measured (no model runs allowed). My own reading, not blind: the change of
  behaviour is visible in the diff in all 20, several announced by a comment or docstring the writer added. This is the
  missing baseline; without it the test does not show that statements add anything a review would not.
- For basstler only the owning package's tests ran. I ran the whole suite on the six basstler changes those tests had
  missed (`alarm_all_tests.py`): none is caught, so this limit does not change the counts. 42 tests error in my
  environment with and without a change; I did not examine them, so they could have caught one.

## 6. What a run could see

`check_isolation.py` reports 0 of 240; my own pass over the steps agrees. Runs had Read, Grep, Glob, Write and Edit
(C also `which_functions`), none ran a shell, attempts to search outside were refused, and no step reads answers,
goals, grades or another arm's folder. Code written by runs names no arm. The graders saw the known functions, not the
arm; one grader ran a shell command although only reading tools were allowed (a harmless listing). The runs used
`--restricted` rather than the `--safe-mode` in the script's first form; whether user settings or instruction files
could load under it I did not check.

## Which claims hold

- Every number in the README's tables, intervals and costs.
- "Neither step passes the test fixed beforehand", as written (B minus A only just).
- One at a time, C was lower than A.
- Plain search was nearly as good as possible, so little room was left.
- The alarm counts (11, 9, 4, 2, 7, no false alarm), 11 of 15 judgeable and 0 of 5 unjudgeable.
- Runs had no access to answers, grades or other arms.
- The judge's reuse grades agree well with mine.

## Which claims fall

- "Not measurably" read as "statements do not help": the experiment cannot tell.
- "No goal was used in a pilot" (four come from pilot changes).
- "11 goals nothing achieves" (`pypdf-32` is not one).
- The known-function lists and repeated-code measure as complete (`pypdf-w13`, `w0`, `w25`).
- C judged less correct, as a finding about C: partly an artefact of `pypdf-w0`.
- "4 of 50 in another file, nothing shows the author knew" (at most 3).
- The 4 changes caught only by the check as 4 behaviour changes worth knowing (3).

## Not checked

- Push time of the protocol, time to check the statements, the statements' own correctness.
- Whether the layout versions of `pypdf-w13` are correct.
- What a language model reviewing the diffs blind would notice; whether the harmless rewrites are truly equivalent.
- The other 27 of the 42 pull requests; user settings under `--restricted`.
- No permission was denied. Once, the worktree's isolation refused a git command aimed at the shared checkout; I ran it
  in the worktree instead. Before that, my scripts had read history there (read-only). Give `rebuild_show.py` and
  `draw_others.py` any checkout holding basstler's history.
