# How much of a pull request is provably harmless? Result

An independent judge checked this result: [judge/REPORT.md](judge/REPORT.md). What changed here
because of it is listed under *Corrections after the judge*.

Fifty merged pull requests, 10,241 changed Python lines. The plan was pushed before
anything was counted: [PROTOCOL.md](PROTOCOL.md). *Harmless* means the program behaves the
same with and without the changed lines.

## Answer

**In the median pull request a reviewer could skip about 7% of the changed Python lines**
(6.9%, 95% interval 4.9% to 11.5%), if a perfect prover existed. Blank lines are left out of
that number, because skipping them saves nothing: the judge found 1,228 of the 1,279 blank
lines in hunks that also hold lines to read.

**The stop rule.** It stops the direction below 20%. The protocol fixed, before counting, that
blank lines count as removed. Counted so, the number is 23.2% (17.9% to 26.9%): not met by the
letter, though the interval includes 20%. By the 7% that a reviewer would notice, it is met,
with the whole interval below 20%.

| Share of changed Python lines a reviewer could skip | Median (95% interval) | Middle half | Range | PRs with 20% or more |
|---|---|---|---|---|
| a) free today: whitespace-ignoring diff, same syntax tree | 0% (0 to 0) | 0 to 0 | 0 to 100 | 2 of 50 |
| b) the existing prover, whole files | 0% (0 to 0) | 0 to 0 | 0 to 36 | 1 of 50 |
| b) the existing prover, single lines | 0% (0 to 0) | 0 to 0 | 0 to 36 | 2 of 50 |
| **c) perfect prover, blank lines removed (decides by the letter)** | **23.2% (17.9 to 26.9)** | 11.0 to 33.9 | 0 to 100 | 27 of 50 |
| **c) blank lines left out of both sides (what a reviewer would notice)** | **6.9% (4.9 to 11.5)** | 0.2 to 27.0 | 0 to 100 | 13 of 50 |
| c) comments and docstrings also removed | 51.6% (41.5 to 56.7) | 25.6 to 62.6 | 0 to 100 | 39 of 50 |

Comments and docstrings are 2,359 of the 10,241 lines. The last row must not be read as
"nobody has to read them": whether they are still true is another question.

More cuts of c, all in `data/summary.json`:

- by group: basstler 25.7%, cram2 21.5%, the 15 independent projects 17.6%;
- source 17.6% (13.6 to 30.0, 40 PRs), tests 28.6% (20.0 to 31.7, 39 PRs);
- blank lines alone 10.7%; without marked import lines 16.0% (12.7 to 22.7);
- only the 30 PRs with at least 50 lines: 23.9%, without blank lines 8.6%;
- all lines pooled, so large PRs weigh more: a 2.0%, b 7.5%, c 31.8%. Two large
  restructurings hold over half of all marked code lines;
- 31 of the 50 PRs also change files that are not Python: 4,554 lines, not judged.

## What the prover misses (b to c)

Of 6,603 changed code lines the readers marked 1,974 (30%). The prover proves 621 of them,
and 35 lines no reader marked.

| Kind | Marked | Proven | Missed | PRs with it |
|---|---|---|---|---|
| moves | 832.5 | 360 | 472.5 | 8 |
| imports | 492.5 | 73 | 419.5 | 32 |
| rewrites | 218.5 | 12 | 206.5 | 14 |
| renames | 292.5 | 154 | 138.5 | 7 |
| formatting | 62 | 22 | 40 | 4 |
| annotations | 36 | 0 | 36 | 4 |
| comments at the end of a code line | 20 | 0 | 20 | 3 |
| other | 12 | 0 | 12 | 3 |
| keyword arguments | 8 | 0 | 8 | 1 |

(Halves: a line read twice counts half for each reader.) Import lines are marked in 32 pull
requests and are the only kind in 16. The median of the 32 has 6.5 marked import lines.

## Do the readers agree?

On the 16 PRs read twice (2,124 code lines) the two readers agree on 96.1% of lines, Cohen's
kappa 0.92 (agreement beyond chance; 1 is perfect). For 13 of the 16 the share is identical;
the largest difference is 5.8 points. Both readers are the same model with the same
instructions, so this shows the marks are repeatable, not that they are right. The judge read
all 15 transcripts: every reader stayed in its own folder.

## Can the prover be trusted? Not yet: 26 misses, target zero

130 edits that look harmless were planted in code of seven drawn PRs. For each, a probe (a
script calling the code) prints something else before and after. The prover called **26 of
130 harmless** (20%; 95% interval 14% to 28%):

| Planted | Called harmless | What goes wrong |
|---|---|---|
| two imports binding the same name, swapped | 9 of 9 | the last one wins; the prover compares the names bound, not which one is last |
| imports of modules that register something, swapped | 8 of 8 | the prover assumes that importing has no side effect |
| a definition moved to a module where one of its names means something else | 8 of 9 | it does not look at the names a moved definition uses at all |
| a method renamed, one use left behind | 1 of 9 | it cannot tell what `I` is in `I.handle_reject(...)` and accepts instead of refusing |
| twelve other kinds | 0 of 95 | |

**The gap for moves is wider than planted.** The judge wrote seven ordinary moves without any
helper trick, and the prover called all seven harmless although each changed the result. In two
of them the moved function fails with `NameError`, because an import or a helper was left
behind. Two swapped star imports are called harmless too. I ran these cases again
(`judge/toy.py`) with the same outcome.

The first and third rows and the rename are gaps in its reasoning; the second is an
assumption. 25 of the 26 needed a small helper module added to both versions, because the drawn
code did not have the situation. The rename (E230, Celery) needed none. So these
rates say what the prover can get wrong, not how often it does in real pull requests.
Every miss with its diff and output is in `data/planted_edits.json`; the list is in
`data/judges.json`.

The prover also proves only 61 of 129 truly harmless edits, and it crashes on the black
repository (2 edits): `definition_files` in `commit_tree.py` reads lines that `splitlines`
cuts at a form feed character in `tests/data/cases/form_feeds.py`.

## The rival: a reader instead of a prover

A new sonnet reader judged the same 259 edits in random order, not told the mix.

| Judge | Harmful called harmless (of 130) | Harmless called harmful (of 129) |
|---|---|---|
| the prover | 26 | 68 |
| reader alone | 0 | 0 |
| reader shown the prover's answer | 0 | 0 |

The reader made no mistake, so the prover's answer could not improve it, and its wrong
answers did not mislead the second reader. **The test was too easy to tell more:** each edit
is small, stands alone, and comes from 26 repeated patterns. The edits are therefore not
independent, and no miss rate for the reader follows from them.

## Are the marks true?

68 marks, up to 8 of each kind, were drawn at random and applied to the version before,
where possible alone, else with their counterpart or the reader's other marks.

- 34 (32 different ones): same outcome of the project's tests, 5 of them the same compiled
  code. This includes 3 that only held with all of that reader's marks.
- 14: neither confirmed nor refuted. 6 versions cannot start, 4 do not compile, and 4 run but
  fail tests that passed before (basstler-128 one mark, basstler-185 two, poetry-11301 one).
  The failures read come from marked lines that need lines *not* marked, such as a checker
  that became a list. A prover of single changes could not hide such marks alone, so the
  ceiling is on the high side.
- 20: cannot run here (16 cram2, 2 pytest-14246, 1 each of basstler-243 and rich-3861 have no
  test run set up; for cram2 the libraries are missing).
- So no mark was shown to be wrong, but only 34 were confirmed. Passing tests show no difference; they prove nothing.

Counts by project: `data/checked_marks.json`. The judge also decided 80 lines blind, half marked
and half not: 3 disagreements, all marked lines, two still arguable after a second look.

## Limits

- No person marked anything, and no reviewer's time was measured. Skipping 23% of lines is
  not saving 23% of the time: blank and import lines take almost none.
- Three chosen groups with fixed weights, so the interval speaks about this mix.
- PRs over 1,500 Python lines are missing (10 met: 3 basstler, 7 cram2). For nine of them the
  judge ran the existing prover: median 4.0% of the lines, range 0 to 60.9%. So large ones
  hold more it can prove, but unevenly. What a perfect prover could do there is unknown.
- Work landed by rebase or pushed directly is missing too.
- 34 PRs have one reader. A few marks are arguable, such as rich-3807, where a size read
  twice is read once.

- The prover measured is the one this branch started from (commit 516a4039). `main` has moved
  on since and was not measured again; the comparison of imports there is still the same.

## Two real examples

- *Harmless, not proven:* rich #3861 replaces `hash((self._color, ..., self._meta))` with
  `hash(_hash_getter(self))`, an `attrgetter` of the same six attributes. Both readers marked
  it. With only this edit applied to the version before, rich's own test suite gave the same
  result for every test: 848 pass and the same 7 fail in both (`data/rich_3861/`). This was run
  by hand after the 68 drawn marks and is not counted among them.
- *Only looks harmless:* mypy #21357 adds the line `import mypyc.primitives.librt_vecs_ops`.
  Importing that module registers new operations in the compiler, and the line is what turns
  them on. Neither reader marked it. This was found by reading, not by running.

## Deviations from the protocol

- Planted edits come from 7 PRs whose code could run here, not all 50.
- An earlier planting run was thrown away before any reader saw it: for some edits only a
  traceback line number or a mock's identity differed. Outputs are now cleaned of both, and
  every probe must print the same twice.
- One harmless edit (E102) turned out empty and is left out: 129, not 130.
- Marks drawn were first 5, then 8 of each kind, to pass 30 conclusive checks.

- Marks were applied with their counterpart, or with all the reader's marks, when one alone
  could not run.
- The split into source and tests is given for c only.
- The readers also marked 9 unchanged lines and 81 lines that are not code; these are ignored.

## Corrections after the judge

- The answer now leads with 7%, not 23.2%. Both were given before; no count changed.
- Two false sentences are gone: that imports are the only kind in *most* pull requests, and that
  most of them are one line.
- "The version does not run" was wrong for 4 of the 14 unclear marks.
- The estimate that the reader misses less than 3% is gone.
- The gap for moves is described as wide as it is, and the advice to keep the prover for pull
  requests that move a lot now waits until it is closed.
- The limits name the rebased and directly pushed work, and three deviations are added.

## Recommendation

Do not build a stronger prover to shorten reviews: the median gain beyond blank lines is
about 7% of the lines, mostly imports and small rewrites. Close the four gaps and the crash
in the existing one before anyone relies on it to skip lines, the gap for moves first. Until
then do not use it to skip moved code. After that it may be worth keeping for the few pull
requests that move or rename a lot.

## Recompute

The clones are plain git clones named `owner__repo`; the commits are in `data/sample.json`.
The prover is the one of this branch.

| Script | Writes |
|---|---|
| `draw.py` | `data/sample.json`, `data/draw.json` |
| `measure.py` | `data/measurements/` (a and b; totals equal git's own count for all 50) |
| `reader_folders.py`, `rival_folders.py` | the readers' folders; prompts in `PROMPTS.md` |
| `summarize.py` | `data/summary.json`, from the measurements and `data/marks/` |
| `plant.py`, `planting.py`, `probes/` | `data/planted_edits.json` |
| `compare_judges.py` | `data/judges.json`, from the edits and `data/rival/` |
| `check_marks.py` | `data/checked_marks.json` |

The judge's scripts are in `judge/`, as written apart from local paths, which now read
`SCRATCH`, `READERS`, `CHECKOUT` and `TRANSCRIPTS`. Copies of this folder and a 10 MB cache that
`look.py` writes are left out.

The scripts of the experiment pass `ruff check`; the probes only format, their lambdas and missing hints stay.
