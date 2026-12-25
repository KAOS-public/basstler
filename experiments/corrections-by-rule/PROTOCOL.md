# Which written rule was behind a pull request's corrections of its own code, and does it come back?

Written and pushed before anything was drawn. Later changes are listed under *Deviations*, each when it happens.

## Question

When a pull request corrects its own code before it is merged, which rule of `AGENTS.md` (at `91e7c74b5`, "main"
below) was behind it, do the same rules come back in later pull requests, and could a script have caught them?
The earlier count (branch `experiment/repeated-corrections`) counted equal small rewrites, not equal rules.

## The three fixed numbers

1. At least 25% of the 200 drawn corrections are ones a rule in `AGENTS.md` asks for. Two readers each see the old
   code, the new code and the commit message and name one rule or "none"; only equal rules count.
2. At least 3 rules without a checker on main each stand behind drawn corrections in at least 5 different pull requests.
3. For at least 3 of the rules of number 2 a short script decides it: it finds at least 60% of that rule's drawn
   corrections, and at least 80% of what it reports, on the old code of all drawn corrections and on 200 random
   functions of main, breaks the rule for a reader who does not know which places were drawn.

All met: those checkers are proposed in order of use, each as one small pull request. Otherwise the report says which
failed and what follows. The measured value decides *met* or *missed*; when the 95% interval holds the limit, the
report says *uncertain* and in which direction the measured value points.

## What is counted

- **Pull requests:** the first-parent merges of main named "Merge pull request #N"; the last 100 whose merge changes
  a Python file that is not left out. Commits: `merge^1..merge^2` without merge commits; a commit whose change to
  Python files was already seen in an earlier pull request (equal `git patch-id`) is left out.
- **Files left out:** any folder named `experiments`, and `dataset` folders (samples that break rules on purpose).
- **A self-correction:** in one block of a commit's diff (`git diff -U0`, renames followed), a run of neighbouring
  lines taken away that `git blame -w -M -C` gives to an earlier commit of the same pull request. Its new code is what
  the block puts in their place, which may be nothing. Blank lines do not end a run. A line of main does.
- **Left out:** blocks whose touched statements are equal before and after, once parsed and without docstrings (pure
  formatting, comments or docstrings alone), and blocks that touch only imports.
- **Mass commits:** a block's *change* is the set of its differing token sequences. A commit in which one equal change
  stands in more than 20 blocks is left out whole and reported apart.
- **Draw:** all self-corrections of the 100 pull requests, shuffled with seed 20261225, taken in that order, skipping
  one when its pull request already has 4, until there are 200. If there are fewer, all are taken and it is said.

## The readers

- No tool for fresh agents is available. A reader is `claude --print --model opus` without tools, settings or files, in
  batches of 30, one fresh run a batch. Prompts and raw answers are kept in `results/`.
- Every rule of `AGENTS.md` gets a number; readers name the number and the rule's first words, or "none" with why: the
  change only *follows* from another change elsewhere, changes *behaviour*, or *other*.
- Each reader has an order of its own (seed 1 and 2). Checked: how many items stand in the same place, and how many
  pairs of neighbours are shared.
- 10 planted items, 5 with an obvious rule and 5 with none, are mixed in. How many each reader gets right is reported.
- They are told neither the question nor the limits. An answer that is missing or cannot be read is asked again once.

## How the numbers are computed

- **Intervals:** 10,000 redraws of whole pull requests (percentile, seed 20261225). In number 2 a pull request drawn
  twice counts as two.
- **Without a checker:** the rule's `checker` on main is `None`, and ruff (main's configuration), the checkers of
  `basstler code-rules check` and `krrood check`, which CI runs, together report fewer than half of its corrections.
- **Caught by a checker that exists:** one of those three reports a line of the old run, in the commit before.
- **Prototypes (number 3):** written for the rules of number 2, those in most pull requests first, at most 5; a rule I
  judge undecidable by a script is named as such. If number 2 gives fewer than 3, number 3 is missed; prototypes are
  still tried for the next rules, as information. They are written from the rule's text and from self-corrections that
  were *not* drawn; the drawn ones of that rule are looked at only after the prototype is committed. The first
  committed version counts.
- A prototype *finds* a correction when it reports a line of the old run. On main it reports lines of the 200 functions
  (drawn with the seed from every function outside the left-out folders).
- **What it reports:** one fresh reader per rule sees every reported place, at most 40 drawn with the seed, mixed with
  as many places it did not report, and says for each whether the marked lines break the rule.
- Before that, each prototype is run on one example that breaks its rule and one clean one.
- **Disagreements counted the other way:** number 1 again when any rule named by either reader counts; number 2 again
  when a rule counts if either names it.

## Deviations

1. (Before the draw.) Formatting is recognised by equal tokens, not by parsed statements; brackets and commas are
   ignored there, so a correction that only adds or removes a pair of brackets is lost. A first version that parsed gave
   the same 2,089 self-corrections and 2 more, both blocks where only imports were taken away. With the token comparison
   a third commit, with 22 equal blocks, counts as a mass commit.
2. (After seeing the answers: 24 of 200 name the same rule, no rule stands in more than 3 pull requests.) The readers
   were told to answer "none" when a block only follows from another change, even if a rule asked for that change. That
   may be too strict for "the rule behind it". Both readers therefore answer a second, wider question
   (`reader_instructions_wide.md`) on the same prompts, by fresh runs. It is reported beside the three numbers and
   decides none of them.
3. (Before any prototype.) Number 2 is missed, so number 3 is missed too; prototypes are tried as information. Of the
   five rules in most pull requests three get a prototype: 29 (never duplicate code), 56 (shared fields in one mixin)
   and 75 (frozen by default). I judge 52 (hard to misuse) undecidable by a script, and 92 (most specific type)
   undecidable without knowing every use of a value.
4. (After the first run of the prototypes.) None of the 200 random *functions* can hold a report on a class, so rules
   56 and 75 get no place on main that way. Added as information: the prototypes run on all files of main, and a fresh
   reader judges 40 of the places each reports there, mixed with 40 it does not report. `measure.py` was rewritten for
   this before any reader saw a place; the prototypes stayed as first committed.
5. The first run of `existing.sh` kept only what the checkers print normally, but two of them print their findings as
   errors, so it would have said "nothing found". It was stopped and run again with both.
6. The intervals of number 3 are Wilson intervals, not redraws of pull requests: 2 or 3 corrections cannot be redrawn.
7. "Without a checker" was to leave out rules whose corrections ruff or `krrood check` mostly report. No rule came near
   5 pull requests, so this was never decided. "Caught" counts any report whose first line is in the run, whatever it is
   about.
8. The limit of 600 lines of scripts is broken: 1,021 lines of Python and 45 of shell; 703 and 45 without docstrings,
   comments and blank lines. There is no test file; the checks are the planted items, the two example files, a second
   way of finding self-corrections (1) and `checks/own_lines.sh`.
9. Three self-corrections of the undrawn pool were printed while testing `collect.py`, before the draw; they may have
   been drawn. The subjects of some drawn commit messages were printed before the prototypes were written, to look for
   personal details; the drawn corrections by rule were first read after the prototypes were committed.
10. A block is shown to the readers whole, not only its run, and cut after 60 lines a side (7 of the 200).

## Recompute

In this folder, with this checkout's packages installed: `collect.py ../.. 91e7c74b5 pool.jsonl`; `readers.py pool.jsonl
results`; `ask.sh results/reader_system_prompt.md results/reader_1 results/reader_1` (and 2; for the wider question
`reader_system_prompt_wide.md`, answers to `results/wide_1`); `counts.py results reader` (or `wide`); `measure.py ../..
91e7c74b5 results`; `ask.sh place_instructions.md <folder> <folder>` for each in `results/places`; `existing.sh
results/sample.json <bin folder> <output> <0 to 3>`; `summary.py results <output>`; `checks/own_lines.sh`.
