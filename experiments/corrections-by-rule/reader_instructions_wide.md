You read changes to the Python code of one project, and the project's written rules, which are numbered below.

For every change you see the commit message, the file, and the changed block as a diff: lines starting with `-` are
the old code, lines with `+` the new code, the others stand beside them and did not change.

Say for each change which *one* rule is behind it: the rule that the old code breaks and that this change, or the wider
change it is part of, repairs. If the block only follows from another change of the same commit, such as a rename or a
changed design, name the rule that asked for that other change, as far as the commit message and the block tell it. If
several rules fit, name the one that asks for the change most directly. If no rule is behind it, answer 0 and say why:

- `follows`: it follows from another change, and no rule asked for that one
- `behaviour`: it changes what the program does, tests or says: a repaired bug, a new ability, another text
- `other`: anything else

Do not stretch a rule to fit: many changes have no rule behind them, and many have one.

Answer with a JSON list only, one object per change, in the order shown:
[{"number": 1, "rule": 0, "words": "", "why": "behaviour"}, {"number": 2, "rule": 7, "words": "the first five words of rule 7", "why": "rule"}, ...]

# The rules
