# Splitting one large pull request: the hypothesis

Written 23 December 2026, 09:50 UTC, before anything was cut and before the code of pull request 486
was read. This file is not edited afterwards; dated notes are only added at its end.

## The problem

Draft pull request 486 ("Review triage: prove module, definition and file moves mechanical") adds
8,340 lines and removes 217 in 171 files. Nobody can read that in one sitting, so it does not land.
121 open plan items stand behind it (told to this experiment, not recomputed). Other people push to
it, the last time this morning, so whatever is done to it must be repeatable.

## The idea

Cut it into an ordered row of parts of about 400 lines. Each part builds on the ones before it, has
its own tests and passes on its own. The cut is **described in a small file**, and a script rebuilds
the whole row from any head of 486 on any `main` and says what no longer fits.

## Words used

- **Part**: one commit of the row, which could be opened as a pull request of its own.
- **Description**: the file that says which file, definition or lines go into which part.
- **Placed**: a changed line is placed when a rule in the description names it. A line no rule names is
  *not placed*, even when the script puts it somewhere so that the row still ends at the right tree.
- **Named by hand** and **named by file**: a line is placed by a rule for one definition or for some
  lines, or by a rule for its whole file. The second kind survives nearly every change by itself, so
  the two are reported apart.
- **Changed lines**: added plus removed lines as `git diff --numstat` counts them.
- **Test data**: files under `test_support/basstler_testing/dataset`. `uv.lock` is generated and counts
  as test data here. Tests themselves count as changed lines.
- **Temporary code**: lines a part holds that the final tree does not, because something it names comes
  in a later part.
- **Green**: `ruff check`, `ruff format --check`, `basstler code-rules check` on the files the part
  changes, and the tests of every package whose files the part changes, all pass on the tree of that
  part.

## The hypotheses, with the numbers that count as success

| | Claim | Success |
|---|---|---|
| H1 | The parts are small enough to read | at least 90 % have at most 400 changed lines without test data, and none more than 600 |
| H2 | Every part stands alone | every part is green on its own tree |
| H3 | Nothing is lost or added | the last tree has the same tree hash as `main` with 486 merged |
| H4 | The cut survives one real commit | the description, written at an older head of 486 and unchanged, places at least 90 % of the changed lines at the head one commit later |
| H4b | It survives a day of real work | the same over all ten commits between f64433fb5 and 259561f13, on the lines named by hand alone |
| H4c | The rebuilt row still works | after those ten commits at least 80 % of the parts are green before anybody touches the description |
| H5 | One part can be understood alone | two fresh readers given one middle part find at least as many of the planted faults as two given the whole, and both say correctly what the part does |
| H6 | The page guides | the first screen says where to start and when to stop in at most 40 words (240 words a minute, ten seconds) |
| H7 | The cut is cheap | temporary code is at most 2 % of the changed lines, that is about 170 |
| H8 | Only a few parts need judgement | the parts that carry decisions hold at most half of the changed lines without test data |

**How the older head is chosen.** The description is written while only f64433fb5 is read, the merge
of `main` that ten later commits of 22 and 23 December build on. It is committed before the script is run on
any later head. H4 is then measured from each of those heads to the next one, and H4b from the first to the last.
Everything that has to be changed in the description afterwards is counted and reported.

**Who reads (H5).** Models started fresh by somebody else than the one who made the cut. Several faults
are planted in the same place in both texts. The answer key stays out of the repository until the
readers have answered; its checksum is in the report.

**Reading minutes** on the page are an estimate from line counts, not a measurement: 10 changed lines a
minute for code that carries a decision, 20 for tests and for code that needs only a look, none for test data
and for parts that need no judgement beyond one minute. No claim rests on them.

## What refutes it

- H1: more than one part in ten above 400, or any above 600. Then the change is too entangled to cut finely.
- H2: any part that is red and cannot be made green by moving lines between parts or by temporary code.
- H3: any difference at all.
- H4: below 90 %. Then the description is as fragile as cutting by hand and the script is not worth keeping.
- H4c: below 80 %. Then each new commit of 486 costs a repair, which is reported in minutes.
- H5: the readers of the part find fewer faults. Then the part hides what a reader needs to know.
- H7: above 2 %. Then the row makes reviewers read code that never ships.

The idea as a whole is refuted by H2, H3 or H5 alone.

## Costs measured without a target

Lines read twice, minutes of tests over the whole row against once, and the size of the description.

## Two cuts

Two different cuts are written down and weighed before one is built: by layer (what everything needs
first, then each user of it) and by capability (each new proof with all it needs, first the one that
can be used soonest). The weighing counts parts, lines read before the first decision, temporary
code, and what each part frees.

## Already seen when this was written

The names and sizes of 486's files, its description and its commit titles, that it merges into today's
`main` without conflict, and that the split of 299 into eleven pull requests was made by
hand along the older pull requests it had merged. `split-mechanical`, a command in the last of those
pieces, cuts a pull request in two (proven mechanical, everything else), not into a row.

## Notes added later

- 23 December 2026: while this was measured, pull request 622, a piece of 486, opened and landed, and 635 and 636, two more pieces, opened below 486. The row therefore first
  got a part for 622 and then parts for 635 and 636. H1, H3, H7 and H8 are measured on the last of these rows.
- H4b can be read in two ways, because imports are placed by the code that uses them and no rule names them. The report gives both numbers.
- H4c was measured a second time, on the row rebuilt without a repair after 622 had landed. That measurement was not planned here.
- 23 December 2026: the four readers of H5 have answered. The readers of the part found 4 and 3 of the 4 faults, those of the whole 4 and 4, so H5 is refuted as written here.
- 23 December 2026: after a judge's reading, part 18 counts as a decision and one test moved from the last part to part 8. H8 is now 16 % instead of 10 %, and H6 is 40 words instead of 37. The checks were run again on the new row.
