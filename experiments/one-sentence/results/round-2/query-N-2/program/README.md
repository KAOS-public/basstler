# Table query program

`python3 main.py` reads tables and queries from standard input.
Values for queries can be given as `--set <name>=<value>` (see 18).
Run the tests with `python3 -m pytest`. Project rules are in `CLAUDE.md`.

## Requirements in force

Each change arrives as one new requirement to someone who has not seen the
earlier ones. Keep this section complete: add the new one and amend whatever
it changes.

### 1. Tables, `from` and `select`

`python3 main.py` reads tables and queries from standard input:

```
table people
name, age
Ann, 31
Bo, 25
end
from people | select age
```

Tables are always well formed; cells may be empty (see 4) or in double quotes
(see 13). Names are
an English letter, then English letters, digits or `_`, and never a word of the
language, now or later. A table's column names differ. An input table may have
the name of a table above it (see 15).

Every other line is a query: `from <table>` with a table defined or saved (see
15) above, then any
stages, each after a `|`. `select <columns>` keeps these comma-separated columns
in this order, ignoring repetitions.

Blank lines are skipped. Spaces around lines, cells, words and signs mean
nothing.

Each query, unless it saves its result (see 15), prints column names, then rows,
joined by `,`. Cells are shown as written, except numbers (see 7) and quoting (see 13):

```
age
31
25
```

or `error line <n>: <message>`, counting all input lines from 1; then an empty
line. Messages: `bad query` (malformed), `unknown table <name>`,
`unknown column <name>`,
`unknown value <name>` (see 18),
`duplicate column <name>` (see 8) and `not a number: <text>` (see 9, 10 and
16); which one is reported, see 6. Exit code: 1 after any
error, otherwise 0.

### 2. Choosing rows with `where`

The stage `where <condition>` (see 14) keeps the rows for which the condition
is true. The simplest condition is a comparison `<value> <sign> <value>` (a value
may be a calculation, see 9 and 16). The signs are `=`, `!=`, `<`, `<=`, `>` and `>=`. A value is a column
name, a number, or a text in double quotes (`""` is missing, see 4). The quoted
text may hold anything, also `|`, and its spaces count; a double quote inside is
written twice (see 13).

```
from people | where age >= 30 | where name != "Bo"
```

A number is written as digits, with an optional `-` directly in front and an
optional `.` with digits behind it: `7`, `-2`, `3.50`. Every cell of this form
is a number, every other cell is a text. A text in double quotes, in a query or
in a table (see 13), is always a text, also `"7"`.

Numbers compare by value, so `3.50` equals `3.5`. Texts compare character by
character by character code, so `Z` comes before `a`. A number and a text are
never equal, and every number is less than every text.

### 3. Capital letters in names

Capital and small letters make no difference in any name that a user chooses,
whatever it names: `from People | select AGE` works for a table `people` with a
column `age`. Two names that differ only in this way are the same name.

A result shows a column name as it was written where the column was created,
for a column of an input table in that table. So the query above prints the
heading `age`. An error message shows an unknown name as the query writes it:
`unknown column AGEE`.

The words of the language itself are always written in small letters;
`From people` is a `bad query`. Cells and texts in double quotes are not names:
`"Bo"` and `"bo"` are different.

### 4. Missing values

A cell of an input table may be empty, as the second one in `Cy, , Oslo`. It is
then a missing value. Blank lines in tables are still skipped. In a query, `""`
is a missing value too, and so is every text that comes out with no characters.

These rules hold everywhere:

- A comparison with a missing value on either side or both is false, also with
  `!=`.
- Anything worked out from single values is missing as soon as one of them is
  missing, whatever the others are, and is then no error.
- Anything worked out over many rows leaves missing values out. If no value
  remains, the outcome is missing.
- Wherever rows or values are put in order, missing ones come last, in either
  direction.
- A missing value prints as nothing: `Cy,,Oslo`.

The conditions `<value> is missing` and `<value> is not missing` test for it:

```
from people | where age is not missing
```

### 5. Sorting

The stage `sort <columns>`, with commas between the columns, puts the rows in
order by the first column, rows that are equal there by the second, and so on.
Values are ordered as `<` orders them (see 2), smallest first. After a column,
the word `desc` turns the order around for this column only:

```
from people | sort city desc, age
```

This sorts by city from last to first, and within a city by age from smallest
to largest. With `desc`, texts therefore stand before numbers. Missing values
come last also with `desc` (see 4).

Rows that are equal in all named columns stay in the order in which they came
in, also with `desc`. If a column is named again, the second mention changes
nothing. The columns of the table stay as they are.

### 6. How errors are found and what they leave behind

These rules hold for every query and every stage.

A malformed query is a `bad query`, whatever else is wrong. Otherwise the query
runs stage by stage from the left, and each stage is finished for all rows
before the next one starts. The first error found is reported and ends the
query.

Within a stage, all names are checked first, from left to right as the query
writes them, even when there are no rows. Then comes `duplicate column` (see
8), also without rows. Only then are values worked with: row
by row from the top, in the order in which the rows came into the stage, and
within a row from left to right as the query writes it. An error in a value is
thus reported only if a row really leads to it (see also 14).

A query with an error prints its error line and nothing else, and has no other
effect. The queries below it run as if it were not there; only the exit code
remembers it.

### 7. How numbers are shown

Every number shown anywhere in a result, wherever it comes from, is rounded to
at most 2 decimals. A number exactly in the middle is rounded away from zero.
Zeros at the end of the decimals, a `.` without decimals and needless zeros in
front are left out, and zero never has a minus sign. This also goes for numbers
copied from input tables:

| number | shown |
|---|---|
| `3.50` | `3.5` |
| `1.005` | `1.01` |
| `-1.005` | `-1.01` |
| `007` | `7` |
| `12.00` | `12` |
| `-0.001` | `0` |

Rounding is only for showing. Everything that compares, sorts or works with a
number uses its exact value, without any loss, also in later stages. So `1.001`
and `1.002` both show as `1` but are not equal.

### 8. Renaming columns

The stage `rename <old> as <new>` gives a column a new name. Several renamings
are separated by commas and happen all at once, so this swaps two names:

```
from people | rename name as city, city as name
```

The columns keep their places. Naming the same old column twice in one stage is
a `bad query`.

No stage of any kind may produce a table in which two columns have the same
name (see 3). Such a stage is an error: `duplicate column <name>`. To find
`<name>`, go through the columns the stage would produce from left to right; it
is the first whose name already stands further left, shown as this second
column would show it. Within a stage this error comes after all errors about
unknown names and before all errors about values.

### 9. Calculating with `let`

The stage `let <name> = <calculation>` adds a column at the right end:

```
from sales | let total = (price + 2) * amount
```

A calculation is a value or combines values with `+`, `-`, `*`, `/` and
parentheses (for texts see also 16). `*` and `/` bind stronger than `+` and `-`; equal strength goes
from left to right. A `-` after a value or after `)` always subtracts, also in
`a -2`; elsewhere it can only be the sign directly in front of a written number,
so `-price` and `- 2` are a `bad query`. Wherever `where` takes a value, it now
takes a calculation: `where price * 2 > 10`.

An operation works out its left side, then its right side even if the left is
missing, then itself. If its left value is a text, the error is
`not a number: <text>`, for example `not a number: Ann`; otherwise the same goes
for its right value. After that, dividing by zero gives a missing value (see
17). An operation with a missing side is missing and no error (see 4).

### 10. Grouping

The stage `group` turns all rows with the same values in some columns into one
row:

```
from people | group city, job: count() as n, average(age) as mean
```

Before the `:` stand one or more columns, separated by commas; one named again
is ignored. After it stand one or more calculations, separated by commas, each
with `as` and a name:

- `count()`: the number of rows
- `sum(<column>)` and `average(<column>)`
- `min(<column>)` and `max(<column>)`: the first and last value in the order of
  `<`, so texts are allowed

The new table has the columns before the `:`, then one per calculation, in the
order written. It has one row for each different combination of values in the
group columns, in the order in which the combinations first appear. For telling
combinations apart, missing is a value like any other.

A text in a column for `sum` or `average` is the error `not a number: <text>`.
As everywhere, `sum`, `average`, `min` and `max` leave missing values out and
are missing if none remains (see 4); `count()` counts every row.

### 11. Joining two tables

The stage `join <table> on <left> = <right>` adds the columns of another table:

```
from people | join towns on city = town
```

`<left>` is a column of the rows so far, `<right>` a column of the named table.
Each row so far is combined with every row of the named table for which
`<left> = <right>` is true (see 2 and 4). A row without a partner disappears.

The new table has the columns so far, then the columns of the named table in
their order, but without `<right>`. The rows follow the order of the rows so
far; the partners of one row follow their order in the named table.

The names are looked up in the order written: the table (`unknown table`),
`<left>`, `<right>`. A name that its table does not have is an
`unknown column`, for `<right>` as well.

### 12. The first and last rows

`first <n>` keeps only the first `n` rows, `last <n>` only the last `n`. `n` is
written with digits only, and may be `0`; `first -1` and `first 1.5` are a
`bad query`. If there are fewer rows, all are kept.

With `by` and one or more columns, separated by commas, the stage counts
separately for each different combination of values in these columns:

```
from people | sort age desc | first 2 by city
```

This keeps the two oldest people of each city. The rows that are kept stay in
the order in which they came in; they are not gathered by city. Rows where the
value is missing count together as one combination, like rows with any other
value. All columns stay.

### 13. Commas and quotes in texts

Whatever stands in a result, a column name or a cell, is put in double quotes if
it contains a comma or a double quote, or starts or ends with a space. Each
double quote inside is then written twice. So the text `Oslo, "old" town` prints
as

```
"Oslo, ""old"" town"
```

Everything else prints without quotes. Error lines never add quotes.

Input tables may use the same form: a cell that starts with a double quote runs
to its closing one, may hold commas, and has its inner double quotes written
twice. Spaces inside the quotes count. Such a cell is always a text, also
`"12"`, and `""` is an empty cell. Column names in input tables are never
quoted.

In any other cell a double quote is an ordinary character, as in `5" pipe`.

In queries, a text in double quotes may also hold double quotes, each written
twice: `where name = "Al ""Ace"" Dee"`.

### 14. `and`, `or`, `not`

`where` takes several conditions at once:

```
from people | where age > 30 and not (city = "Oslo" or city is missing)
```

A condition is a comparison, a test with `is missing` or `is not missing`, `not`
followed by a condition, or conditions joined by `and` and `or`, and can be put
in parentheses. `not` binds strongest, then `and`, then `or`. So
`not a = 1 and b = 2` means `(not a = 1) and b = 2`.

A condition is always either true or false, and `not` turns one into the other:
where `age > 30` is false for whatever reason, `not age > 30` is true.

The left side of `and` and `or` is worked out first. If it already decides the
outcome, the right side is not worked out for this row, so no value in it can
cause an error. Names are checked on both sides in any case.

### 15. Saving a result

`save <name>` keeps the result of a query as a table that all queries below can
use like any other table:

```
from people | where age >= 18 | save adults
from adults | select name
```

`save` can only be the last stage; anywhere else it is a `bad query`. A query
that ends with it prints nothing at all, not even the empty line. (If it has an
error, it prints the error as usual and saves nothing, see 6.) The saved table
holds the columns and rows as they are at that point, and does not change when
the tables it came from are replaced later.

If a table with this name already exists (see 3), the saved table takes its
place, even when the query itself reads the old one:
`from people | first 10 | save people`. In the same way, an input table may use
the name of a table above it and takes its place from there on.

### 16. Working with texts

Calculations can also work with texts:

- `a & b` puts two values together as one text: `name & " from " & city`
- `upper(x)` and `lower(x)` change all letters to capital or small letters, even
  if the text gets longer: `ß` becomes `SS`
- `length(x)` is the number of characters, a number

`x` can be any calculation, for example `upper(name & city)`. `&` binds weaker
than `+` and `-` and goes from left to right, so `"No. " & n + 1` adds first.
It binds stronger than the comparison signs.

These four also take numbers. A number is then used as the text that a result
would show for it (see 7): with `3.50` in `price`, `price & "x"` is `3.5x` and
`length(price)` is `3`. What `&`, `upper` and `lower` give is always a text,
even if it looks like a number: `1 & 2` is the text `12`, and `(1 & 2) + 1` is
the error `not a number: 12`.

As everywhere, each of the four is missing if a value it works on is (see 4).

### 17. Dividing by zero

Dividing by zero is not an error. The outcome is a missing value (see 4), and
the query goes on:

```
table sales
item, price, amount
pen, 6, 3
cap, 8, 0
end
from sales | let each = price / amount
```

prints

```
item,price,amount,each
pen,6,3,2
cap,8,0,
```

This holds for zero in every form, also `0.00` and a calculation such as
`(amount - amount)`. The sides of `/` are still checked for texts first (see 9):
`"a" / 0` is the error `not a number: a`.

### 18. Values from the command line

Queries can use values given at the start:

```
python3 main.py --set limit=30 --set town=Oslo
```

In a query, `$limit` stands for the value, wherever a text in double quotes may
stand: `where age > $limit and city = $town`. The `$` stands directly before
the name.

The value is everything after the first `=`. If all of it has the form of a
number (see 2), it is a number; otherwise it is a text exactly as given, with its
spaces and quotes. If nothing follows the `=`, the value is empty, which is a
missing value (see 4). If a name is set twice, the later value counts.

A `$` name that was not set is the error `unknown value <name>`, shown without
the `$`. It is an error about a name, like an unknown column (see 6).

Arguments may only be such pairs of `--set` and `<name>=<value>`, with a name
formed like a column name (words of the language are allowed). Otherwise the
program prints only `error: bad arguments` and ends with exit code 2.

### 19. Turning values into columns

The stage `pivot <column>: <calculation>` makes a column out of every value of a
column:

```
from sales | pivot quarter: sum(amount)
```

With the columns `shop, quarter, amount` this gives `shop,Q1,Q2`. The
calculation is one of `count()`, `sum`, `average`, `min` and `max`, written as
in `group` (see 10) but without `as`.

First, rows whose `<column>` is missing are dropped. The columns not named in the
stage stay, in their order; the rest of the stage makes one row for each
different combination of their values, in order of first appearance, missing
being a value like any other. If no columns stay, all remaining rows form one
combination; without any, there is no row.

Then follows one column for each different value of `<column>`, smallest first,
named with the value as a result shows it (see 7), before any quotes are added
(see 13). Its cells hold the calculation over the rows with this combination and
this value; without such rows the cell is missing, also for `count()`.

### 20. Putting tables below each other

The stage `append <table>` adds all rows of another table below the rows so far:

```
from january | append february | sort day
```

Columns belong together when they have the same name (see 3), wherever they
stand in the two tables. The columns so far come first and keep their order and
names. Columns that only the named table has follow on the right, in the order
of that table. Where a row comes from a table without a certain column, its cell
there is missing (see 4). So `a,b` with the row `1,2`, followed by `append` of a
table `b,c` with the row `3,4`, gives:

```
a,b,c
1,2,
,3,4
```

Rows are never merged or dropped, even if they are equal. A table can be
appended to itself. A table that does not exist is an `unknown table`.

## Choices made where the requirements are silent

- One of the words of the language (`table`, `end`, `from`, `select`, `where`,
  `is`, `not`, `missing`, `sort`, `desc`, `rename`, `as`, `let`, `group`,
  `count`, `sum`, `average`, `min`, `max`, `join`, `on`,
  `first`, `last`, `by`, `and`, `or`, `save`, `upper`, `lower`, `length`,
  `pivot`, `append`) used as a name in a query is a `bad query`.
  Written with a capital, as in `Where`, it is not that word and
  is read as a name.
- A line opens a table only if it is exactly `table <name>`; anything else,
  such as a stray `end`, is a query.
- Tabs count as spaces, so a result also quotes a text that starts or ends with
  a tab.
- A renamed column is created by `rename`, so it is shown as the new name is
  written there, also if only capital letters change (`rename age as Age`).
- `let` keeps the kind of a value: after `let x = "7"`, `x` holds a text, which
  is shown as written and is not a number.
- Results of calculations are exact, also of divisions: `1 / 3 * 3` equals `1`.
- A character is a Unicode code point, so a letter written with a separate
  accent mark counts as two. `upper` and `lower` follow Unicode's rules.
- The names of given values are names a user chooses, so capitals make no
  difference in them (see 3): `--set Town=Oslo` sets `$town`, and the later of
  `--set a=1 --set A=2` counts.
- With bad arguments, nothing is read from standard input.
- A table without rows has no combinations, so `group` gives no rows.
- A column named again after `by` is ignored, as in `group`.
- Different values that `pivot` names alike, such as `1.001` and `1.002`, the
  number `1` and the text `"1"`, or `a` and `A`, give `duplicate column` (see
  8). So does a value that names a column that stays. The error comes before all
  errors in values.
- Dropped rows of `pivot` cause no errors.
- A column that `pivot` names from a value may not have the form of a name; no
  query can then write it, until it is gone.
- A result without any column, which `pivot` gives when no column stays and no
  row remains, prints an empty heading line, then the usual empty line.
- A group column is shown with the name it had in the table that came in.
- A row of a one-column result whose value is missing prints as an empty line.
  In an input table such a row is written `""`, since blank lines are skipped.

## Layout

- `main.py` – entry point and exit code
- `parameters.py` – reads the `--set` arguments, and the `$<name>` operand
- `interpreter.py` – reads the input, prints results and errors
- `table.py` – the `Table` type, reading a table block, and `name_key`, by which
  all names are looked up and compared
- `tokens.py` – words, signs, numbers, quoted texts, names, reserved words
- `query.py` – parses and runs a query, and saves its result for `save`
- `stages.py` – one class per stage; explains how to add one
- `conditions.py` – the conditions of `where`: comparisons, `is missing`, `not`,
  `and`, `or`
- `calculations.py` – parsing and working out calculations
- `nesting.py` – operator order and parentheses, for calculations and conditions
- `aggregates.py` – parsing and working out the calculations of `group` and `pivot`
- `values.py` – columns and constants, how cells and texts become values, the
  missing value, how values are shown, and quoting in results
- `errors.py` – error messages raised by queries
