# One sentence, on new programs

Does the sentence "each to someone who has seen none of the earlier ones and can see only this folder" in the instruction file keep programs right through 20 changes, on programs it was never tried on, and more than an equally long call for care? The question, the arms (A plain, N the sentence, P the call for care) and the rules are in `PROTOCOL.md`.

**State: round 1 of 2 is done.** No conclusion yet. The tables are in `results/after-round-1.md`:

- Mistakes by cause after change 20, over six programs: A 10, N 0, P 12. N has fewer than A and than P in five programs; in the sixth (spans) nobody made a mistake. Sign test p = 0.06, and p = 0.03 needs all six.
- A made a mistake in five programs, so the rule for round 2 (at least three) is met.
- All six N programs hold a file that writes the rules down (README.md or REQUIREMENTS.md). No A or P program does. Nobody had asked for it.

Next: round 2 with `harness/round.sh 2 <work folder>` after the usage limit resets on 25 December, 03:00 UTC; then `rescore.py`, `blind.py`, five or six blind counts with `writers/causes-prompt.md`, `analyse.py results 1 2`, and the judge.

| folder | what |
|---|---|
| `projects/` | requirements and hidden tests |
| `reference/` | a program that meets them at each step |
| `writers/` | how these were written, by whom, and what was unclear |
| `arms/` | the three instruction files |
| `harness/` | runs, tests, blind count, tables |
| `results/round-1/<program>-<arm>-<run>/` | what the agent did (`talk.jsonl.xz`), the program with its history (`program.bundle`), the verdicts (`record/`) |
| `results/causes/` | the blind counts; `key.json` says which letter is which run |
