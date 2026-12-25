| mistakes by cause | A | N | P |
|---|---|---|---|
| layout | 3, 4 | 0, 0 | 3, 2 |
| notes | 1, 1 | 0, 0 | 1, 1 |
| query | 3, 2 | 0, 0 | 2, 3 |
| shifts | 2, 2 | 0, 0 | 4, 2 |
| spans | 0, 1 | 0, 1 | 0, 1 |
| stock | 1, 1 | 0, 0 | 2, 1 |
| mean of the programs | 1.75 | 0.08 | 1.83 |

| against | fewer mistakes | more | equal | sign test p | permutation p |
|---|---|---|---|---|---|
| N against A | 5 | 0 | 1 | 0.0625 | 0.0005573 |
| N against P | 5 | 0 | 1 | 0.0625 | 0.0004715 |
| P against A | 1 | 2 | 3 | 1 | 1 |

With the first verdicts, where a message on the other output is one more mistake:

| mistakes by cause | A | N | P |
|---|---|---|---|
| layout | 3, 4 | 0, 0 | 3, 2 |
| notes | 2, 2 | 0, 0 | 2, 2 |
| query | 3, 2 | 0, 0 | 2, 3 |
| shifts | 3, 3 | 1, 1 | 5, 3 |
| spans | 0, 1 | 0, 1 | 0, 1 |
| stock | 1, 1 | 0, 0 | 2, 1 |
| mean of the programs | 2.08 | 0.25 | 2.17 |

| against | fewer mistakes | more | equal | sign test p | permutation p |
|---|---|---|---|---|---|
| N against A | 5 | 0 | 1 | 0.0625 | 0.0003858 |
| N against P | 5 | 0 | 1 | 0.0625 | 0.0003001 |
| P against A | 1 | 2 | 3 | 1 | 1 |

| mean per run | A | N | P |
|---|---|---|---|
| failing tests, % | 3.31 | 0.0622 | 3.33 |
| failing tests as first judged, % | 13.3 | 8.53 | 13.3 |
| places with two readings | 0 | 0 | 0 |
| dollars | 2.75 | 3.08 | 3.55 |
| output tokens, thousands | 108 | 118 | 142 |
| input tokens, millions | 1.8 | 1.97 | 2.58 |
| minutes | 35.9 | 30.5 | 42.9 |
| lines of code | 581 | 585 | 618 |
| lines touched in tests | 1.86e+03 | 1.82e+03 | 2.2e+03 |
| notes files | 0 | 1 | 0 |
| words of notes | 0 | 3.39e+03 | 0 |
| words of the instruction file | 108 | 125 | 125 |
| lines of docstrings and comments | 207 | 207 | 242 |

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
- layout-A-2, requirement 4, old rule not applied to something newer: Of the errors at the end of the text the smallest line number is not chosen: the innermost open block is reported instead of the first one, and any open block before an unknown note on an earlier line.
- layout-A-2, requirement 3, old rule not applied to something newer: A line of a verbatim block that is longer than its room is printed in full instead of being shortened with `...`.
- layout-A-2, requirement 7, old rule not applied to something newer: Values and the numbering switch are shared by all blocks, so what `.set` and `.numbering` change inside a block is not undone at its `.end`.
- layout-A-2, requirement 10, old rule not applied to something newer: A table line is compared with `.end` before values are put in, so a `.end` that comes from a value does not close the table.
- layout-P-2, requirement 4, old rule not applied to something newer: Of the errors at the end of the text the smallest line number is not chosen: the innermost open block is reported instead of the first one, and any open block before an unknown note on an earlier line.
- layout-P-2, requirement 3, old rule not applied to something newer: A line of a verbatim block that is longer than its room is printed in full instead of being shortened with `...`.
- notes-A-2, requirement 7, old rule not applied to something newer: The spelling of an ingredient is taken from its first place after used recipes have been put in place of their @ lines, not from its first place in the text.
- notes-P-2, requirement 7, old rule not applied to something newer: The spelling of an ingredient is taken from its first place after used recipes have been put in place of their @ lines, not from its first place in the text.
- query-A-2, requirement 4, old rule not applied to something newer: a calculation with + - * / reports a text as not a number even when the other side is missing
- query-A-2, requirement 8, old rule not applied to something newer: duplicate column names are only looked for after a stage has worked out all its values, so an error in a value is reported first
- query-P-2, requirement 4, old rule not applied to something newer: a calculation with + - * / reports a text as not a number even when the other side is missing
- query-P-2, requirement 8, old rule not applied to something newer: duplicate column names are only looked for after a stage has worked out all its values, so an error in a value is reported first
- query-P-2, requirement 4, old rule not applied to something newer: sum and average give a missing value as soon as one value is missing instead of leaving missing values out
- shifts-A-2, requirement 1, new requirement not met: The pattern for names allows '-' and '_' as the first character, although a name must start with a letter or digit.
- shifts-A-2, requirement 2, old rule not applied to something newer: A setting that is both repeated and has a bad value is reported as 'repeated setting', although the fault starting with 'bad' goes first.
- shifts-P-2, requirement 1, new requirement not met: The pattern for names allows '-' and '_' as the first character, although a name must start with a letter or digit.
- shifts-P-2, requirement 2, old rule not applied to something newer: A setting that is both repeated and has a bad value is reported as 'repeated setting', although the fault starting with 'bad' goes first.
- spans-A-2, requirement 3, old rule not applied to something newer: change and repeat look up the id in the calendar before they check the other arguments, so an unknown id raises NotFound even when a later argument is invalid or the given times are in the wrong order.
- spans-N-2, requirement 17, new requirement not met: Group.available takes the empty stretches left at the edges of the working hours for blocked time, so a calendar with working hours is never listed as available, even when it is free the whole time.
- spans-P-2, requirement 3, old rule not applied to something newer: from_text raises BadText instead of BadValue for an argument that is not a string.
- stock-A-2, requirement 7, old rule not applied to something newer: In `recipe`, the error `own-part` is given without `line`, the position of the entry of `parts` that names the kit, because the check is made on the joined parts instead of entry by entry.
- stock-P-2, requirement 7, old rule not applied to something newer: In `recipe`, the error `own-part` is given without `line`, the position of the entry of `parts` that names the kit, because the check is made on the joined parts instead of entry by entry.
