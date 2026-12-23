# Places with two possible readings (no test covers them)

1. Requirement 4 with 9: `(name * 2) + age` where `age` is missing and `name` is a text. Either the whole outcome is missing and no error ("whatever the others are"), or the inner `name * 2` is an error before the sum is reached.
2. Requirement 17 with 4: a missing value divided by a text (`age / name`), or the reverse. Either missing and no error (4), or `not a number: <text>` ("with a text on either side, the error stays").
3. Requirement 1 with 4: a blank line inside an input table with one column. Either it is skipped as a blank line, or it is a row with a missing value.
4. Requirement 9 with 1: `a - - 2` and `- 2` with a space behind the sign. Either a `bad query`, as the `-` of a number stands directly in front, or the number `-2`, as spaces around signs mean nothing.
5. Requirement 19: `pivot` when no columns stay and no rows are left. Either one row without cells ("all rows form one combination"), or no row.
6. Requirement 13: an unquoted input cell with a double quote further inside, such as `5" pipe`. Either still not allowed (1), or a text with that quote.
7. Requirement 16: letters whose capital form has another length, such as `ß`. Either they become `SS` or stay.
8. Requirement 18: a word of the language as the name in `--set`, such as `--set first=1`. Either allowed ("formed like a column name"), or `bad arguments`, as names are never a word of the language.
