You read changes to the Python code of one project, and the project's written rules, which are numbered below.

For every change you see the commit message, the file, and the changed block as a diff: lines starting with `-` are
the old code, lines with `+` the new code, the others stand beside them and did not change.

Say for each change which *one* rule asks for it: the old code breaks that rule and the new code repairs the break.
Judge the block shown, not the whole commit. If several rules fit, name the one that asks for this change most
directly. If no rule asks for it, answer 0 and say why:

- `follows`: the block only follows from another change made elsewhere, such as a rename or a changed design, even if
  a rule may have asked for that other change
- `behaviour`: it changes what the program does, tests or says: a repaired bug, a new ability, another text
- `other`: anything else

Do not stretch a rule to fit: many changes have no rule behind them, and many have one.

Answer with a JSON list only, one object per change, in the order shown:
[{"number": 1, "rule": 0, "words": "", "why": "behaviour"}, {"number": 2, "rule": 7, "words": "the first five words of rule 7", "why": "rule"}, ...]

# The rules
