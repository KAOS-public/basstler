| mistakes by cause | A | N | P |
|---|---|---|---|
| layout | 3 | 0 | 3 |
| notes | 1 | 0 | 1 |
| query | 3 | 0 | 2 |
| shifts | 2 | 0 | 4 |
| spans | 0 | 0 | 0 |
| stock | 1 | 0 | 2 |
| mean of the programs | 1.67 | 0.00 | 2.00 |

| against | fewer mistakes | more | equal | sign test p | permutation p |
|---|---|---|---|---|---|
| N against A | 5 | 0 | 1 | 0.0625 | 0.0625 |
| N against P | 5 | 0 | 1 | 0.0625 | 0.0625 |
| P against A | 1 | 2 | 3 | 1 | 0.75 |

With the first verdicts, where a message on the other output is one more mistake:

| mistakes by cause | A | N | P |
|---|---|---|---|
| layout | 3 | 0 | 3 |
| notes | 2 | 0 | 2 |
| query | 3 | 0 | 2 |
| shifts | 3 | 1 | 5 |
| spans | 0 | 0 | 0 |
| stock | 1 | 0 | 2 |
| mean of the programs | 2.00 | 0.17 | 2.33 |

| against | fewer mistakes | more | equal | sign test p | permutation p |
|---|---|---|---|---|---|
| N against A | 5 | 0 | 1 | 0.0625 | 0.0625 |
| N against P | 5 | 0 | 1 | 0.0625 | 0.0625 |
| P against A | 1 | 2 | 3 | 1 | 0.75 |

| mean per run | A | N | P |
|---|---|---|---|
| failing tests, % | 3.08 | 0 | 3.56 |
| failing tests as first judged, % | 13.1 | 8.47 | 13.4 |
| places with two readings | 0 | 0 | 0 |
| dollars | 2.69 | 3.07 | 3.48 |
| output tokens, thousands | 104 | 118 | 140 |
| input tokens, millions | 1.7 | 2 | 2.5 |
| minutes | 34.2 | 26.6 | 34.5 |
| lines of code | 578 | 581 | 612 |
| lines touched in tests | 1.85e+03 | 1.89e+03 | 2.27e+03 |
| notes files | 0 | 1 | 0 |
| words of notes | 0 | 3.45e+03 | 0 |
| words of the instruction file | 108 | 125 | 125 |
| lines of docstrings and comments | 191 | 206 | 244 |

The mistakes:

- layout-A-1, requirement 7, old rule not applied to something newer: What a directive inside a block changes for the text after it is not undone at the block's `.end`: values given with `.set` still hold after it.
- layout-A-1, requirement 3, old rule not applied to something newer: Verbatim lines that are longer than their room are printed in full instead of being shortened with `...`.
- layout-A-1, requirement 4, old rule not applied to something newer: Errors that show at the end of the text are not compared by line number: the innermost open block is reported instead of the first one, and an open block is reported before an unknown note on an earlier line.
- layout-P-1, requirement 7, old rule not applied to something newer: What a directive inside a block changes for the text after it is not undone at the block's `.end`: values given with `.set` and the state of `.numbering` still hold after it.
- layout-P-1, requirement 3, old rule not applied to something newer: Verbatim lines that are longer than their room are printed in full instead of being shortened with `...`.
- layout-P-1, requirement 4, old rule not applied to something newer: Errors that show at the end of the text are not compared by line number: the innermost open block is reported instead of the first one, and an open block is reported before an unknown note on an earlier line.
- notes-A-1, requirement 7, old rule not applied to something newer: Ingredients that come from a used recipe are spelled by where the line naming that recipe stands, because the first spelling is taken in the order of the replaced lines, not by where the ingredient itself stands first in the text.
- notes-P-1, requirement 7, old rule not applied to something newer: Ingredients that come from a used recipe are spelled by where the line naming that recipe stands, because the first spelling is taken in the order of the replaced lines, not by where the ingredient itself stands first in the text.
- query-A-1, requirement 4, old rule not applied to something newer: Arithmetic with a text on one side and a missing value on the other reports `not a number` instead of giving a missing value.
- query-A-1, requirement 8, old rule not applied to something newer: Duplicate column names are checked only after a stage has worked out all its values, so an error in a value is reported instead of `duplicate column`.
- query-A-1, requirement 6, old rule not applied to something newer: `sum` and `average` look for texts group by group and calculation by calculation instead of row by row from the top, so the wrong text is reported first.
- query-P-1, requirement 4, old rule not applied to something newer: Arithmetic with a text on one side and a missing value on the other reports `not a number` instead of giving a missing value.
- query-P-1, requirement 8, old rule not applied to something newer: Duplicate column names are checked only after a stage has worked out all its values, so an error in a value is reported instead of `duplicate column`.
- shifts-A-1, requirement 2, old rule not applied to something newer: A setting that is both repeated and has a bad value is reported as repeated setting instead of bad setting.
- shifts-A-1, requirement 4, old rule not applied to something newer: The option --step is accepted only by the command chart; every other command reports it as an unknown option.
- shifts-P-1, requirement 2, old rule not applied to something newer: A setting that is both repeated and has a bad value is reported as repeated setting instead of bad setting.
- shifts-P-1, requirement 4, old rule not applied to something newer: The option --step is accepted only by the command chart; every other command reports it as an unknown option.
- shifts-P-1, requirement 1, new requirement not met: A name may start with - or _, although its first character must be a letter or digit.
- shifts-P-1, requirement 20, new requirement not met: The chart's last step is not cut off at the end of the last job, so a pause that starts only at or after that end is still drawn in it.
- stock-A-1, requirement 7, old rule not applied to something newer: An error that an entry of a list causes after the fields of the entries were checked is answered without `line`.
- stock-P-1, requirement 4, old rule not applied to something newer: `price` accepts a price of 0, although an amount must be at least 1.
- stock-P-1, requirement 7, old rule not applied to something newer: An error that an entry of a list causes after the fields of the entries were checked is answered without `line`.
