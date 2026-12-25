# Places that can be read in two ways (no test written)

1. Requirements 6 and 18, order of the output lines. `tower` lines come "after the score lines, before the last line"; the team sums come "after the four score lines". Reading 1: scores, team sums, towers. Reading 2: scores, towers, team sums. No test prints a team game with a tower of height 2 or 3 on the board.
2. Requirements 1 and 2, extra spaces. "Single spaces separate words". Reading 1: two spaces in a row, or a space at the start or end of a line, make the line wrong. Reading 2: they are harmless, as the requirement only describes what records look like.
3. Requirement 9, `size` and other numbers with leading zeros. For `stones` they are forbidden in words; for `players 02` or `size 07x4` nothing is said. Reading 1: `bad header`. Reading 2: the number counts.
4. Requirement 22, `reach` without a cell or with more than one argument. Reading 1: `bad cell`. Reading 2: a wrong use of the program about which nothing is said.
