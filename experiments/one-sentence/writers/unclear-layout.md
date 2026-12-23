# Places with two readings (no test written)

1. Requirement 12, numbers: only `7`, `-12` and `3.50` are shown. Whether `.5`, `5.`, `+3`, `007` or `1,000` count as numbers is open: yes, or no and the column stands left.
2. Requirement 12, a row of empty cells only (`|`): printed as an empty line, or left out. For a table with only such a row: "Without rows nothing is printed" may or may not apply.
3. Requirement 11, columns without any content: a part that prints nothing (requirement 4), or one empty line because the columns stand there.
4. Requirement 10, "Errors show a name as it is written at that place": when the name itself comes from a value (`.set {n} x` with `n` = `2nd`), it is shown as `2nd` (after replacing) or as `{n}` (as in the input).
5. Requirement 2, an empty value (`--width ""`): the line is `error: bad value: --width: ` with a space at its end, or without it because no printed line ends in a space (requirement 1).
6. Requirement 10, steps 10 to 17, `{{tea}}` with a value for `tea`: the inner `{tea}` is replaced, or the first `{` opens something that is no name and the text stays as written.
7. Requirement 9, a verbatim block that holds only blank lines, printed as the whole output: those empty lines, or nothing. Not visible in the answers, as line ends at the end are dropped.
