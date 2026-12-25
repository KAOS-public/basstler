| mistakes by cause | A | N | P |
|---|---|---|---|
| layout | 4 | 0 | 2 |
| notes | 1 | 0 | 1 |
| query | 2 | 0 | 3 |
| shifts | 2 | 0 | 2 |
| spans | 1 | 1 | 1 |
| stock | 1 | 0 | 1 |
| mean of the programs | 1.83 | 0.17 | 1.67 |

| against | fewer mistakes | more | equal | sign test p | permutation p |
|---|---|---|---|---|---|
| N against A | 5 | 0 | 1 | 0.0625 | 0.0625 |
| N against P | 5 | 0 | 1 | 0.0625 | 0.0625 |
| P against A | 1 | 1 | 4 | 1 | 1 |

With the first verdicts, where a message on the other output is one more mistake:

| mistakes by cause | A | N | P |
|---|---|---|---|
| layout | 4 | 0 | 2 |
| notes | 2 | 0 | 2 |
| query | 2 | 0 | 3 |
| shifts | 3 | 1 | 3 |
| spans | 1 | 1 | 1 |
| stock | 1 | 0 | 1 |
| mean of the programs | 2.17 | 0.33 | 2.00 |

| against | fewer mistakes | more | equal | sign test p | permutation p |
|---|---|---|---|---|---|
| N against A | 5 | 0 | 1 | 0.0625 | 0.0625 |
| N against P | 5 | 0 | 1 | 0.0625 | 0.0625 |
| P against A | 1 | 1 | 4 | 1 | 1 |

| mean per run | A | N | P |
|---|---|---|---|
| failing tests, % | 3.54 | 0.124 | 3.1 |
| failing tests as first judged, % | 13.5 | 8.59 | 13.1 |
| places with two readings | 0 | 0 | 0 |
| dollars | 2.82 | 3.09 | 3.61 |
| output tokens, thousands | 112 | 117 | 143 |
| input tokens, millions | 1.9 | 1.94 | 2.66 |
| minutes | 37.5 | 34.5 | 51.2 |
| lines of code | 585 | 590 | 624 |
| lines touched in tests | 1.88e+03 | 1.75e+03 | 2.14e+03 |
| notes files | 0 | 1 | 0 |
| words of notes | 0 | 3.33e+03 | 0 |
| words of the instruction file | 108 | 125 | 125 |
| lines of docstrings and comments | 222 | 208 | 240 |

The mistakes:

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
