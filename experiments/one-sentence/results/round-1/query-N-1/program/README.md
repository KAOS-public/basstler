# Table queries

`python3 main.py` reads tables and queries from standard input. Values for
queries can be given with `--set <name>=<value>`.
Run the tests with `python3 -m pytest`.

This file records everything required so far. It stays in force unless a new
requirement changes it, so keep it up to date.

## Required behaviour

### Input

```
table people
name, age
Ann, 31
Bo, 25
end
from people | select age
```

- A table is a `table <name>` line, a line of column names, rows, and `end`.
  If a table of this name already exists, this one takes its place from there
  on. Tables are always well formed. A cell may be empty, as the second one in
  `Cy, , Oslo`: it is a missing value.
- A cell that starts with a double quote runs to its closing one, may hold
  commas, and has its inner double quotes written twice: `"Oslo, ""old"" town"`.
  Spaces inside the quotes count. Such a cell is always a text, also `"12"`, and
  `""` is an empty cell. In any other cell a double quote is an ordinary
  character, as in `5" pipe`.
- Column names in input tables are never quoted.
- Names are an English letter, then English letters, digits or `_`, and never a
  word of the language, now or later. A table's column names differ.
- Capital and small letters make no difference in any name the user chooses,
  whatever it names: two names that differ only in this way are the same name.
  Cells and quoted texts are not names: `"Bo"` and `"bo"` differ.
- The words of the language are always written in small letters: `From people`
  is a `bad query`.
- Every other line is a query: `from <table>` with a table defined above, then
  any stages, each after a `|`. Here and below, a table is defined by a `table`
  line or by `save`.
- Blank lines are skipped. Spaces around lines, cells, words and signs mean
  nothing.

### Values from the command line

`python3 main.py --set limit=30 --set town=Oslo`

- In a query, `$limit` stands for the value of `limit`, wherever a text in
  double quotes may stand: `where age > $limit and city = $town`. The `$`
  stands directly before the name.
- The value is everything after the first `=`. If all of it has the form of a
  number, it is a number; otherwise it is a text exactly as given, with its
  spaces and quotes. If nothing follows the `=`, the value is missing.
- A name is formed like a column name, but may also be a word of the language.
  As with every name, case does not count. If a name is set twice, the later
  value counts.
- A `$` name that was not set is the error `unknown value <name>`, shown without
  the `$`. It is an error about a name, like an unknown column.
- The arguments may only be such pairs of `--set` and `<name>=<value>`.
  Otherwise the program prints only `error: bad arguments` and ends with exit
  code 2.

### Stages

- `select <columns>` keeps these comma-separated columns in this order, ignoring
  repetitions.
- `sort <columns>` puts the rows in order by the first of these comma-separated
  columns, rows equal there by the second, and so on. Values are ordered as `<`
  orders them, smallest first. `desc` after a column reverses the order for that
  column only, so texts then stand before numbers. Rows equal in all named
  columns stay in the order in which they came in, also with `desc`. A second
  mention of a column changes nothing. The table's columns stay as they are.
- `rename <old> as <new>` gives a column a new name. Several renamings are
  separated by commas and happen all at once, so
  `rename name as city, city as name` swaps two names. The columns keep their
  places. Naming the same old column twice in one stage is a `bad query`.
- `let <name> = <calculation>` adds a column at the right end, holding what the
  calculation gives in each row: `let total = (price + 2) * amount`.
- `group <columns>: <aggregations>` turns all rows with the same values in these
  comma-separated columns into one row. A column named again is ignored. See
  "Grouping".
- `pivot <column>: <calculation>` makes a column out of every value of a
  column. See "Turning values into columns".
- `join <table> on <left> = <right>` adds the columns of another table. See
  "Joining".
- `append <table>` puts the rows of another table below the rows so far. See
  "Appending".
- `first <n>` keeps only the first `n` rows, `last <n>` only the last `n`; if
  there are fewer, all are kept. `n` is written with digits only and may be `0`,
  so `first -1` and `first 1.5` are a `bad query`.
- `first <n> by <columns>` and `last <n> by <columns>` count separately for each
  different combination of values in these comma-separated columns. Values are
  the same as for `group`: missing is a value like any other. A column named
  again changes nothing. The kept rows stay in the order in which they came in,
  not gathered by combination, and all columns stay:
  `from people | sort age desc | first 2 by city`.
- `where <condition>` keeps the rows for which the condition is true. See
  "Conditions".
- `save <name>` keeps the result as a table. See "Saving".

### Calculations and values

- A value is a column name, a number, a text in double quotes, or a `$` name
  (see "Values from the command line"). The quoted
  text may hold anything, also `|`, and its spaces count. Each double quote in
  it is written twice: `where name = "Al ""Ace"" Dee"`.
- A number is digits, with an optional `-` directly in front and an optional
  `.` with digits behind it: `7`, `-2`, `3.50`. Every unquoted cell of this
  form is a number, every other cell is a text. A quoted text is always a text, also
  `"7"`.
- Numbers compare by value (`3.50` equals `3.5`), texts by character codes
  (`Z` comes before `a`). A number and a text are never equal, and every
  number is less than every text.
- A calculation is a value or combines values with `+`, `-`, `*`, `/` and
  parentheses. `*` and `/` bind stronger than `+` and `-`, and these stronger
  than `&`; equal strength goes from left to right. `&` and the functions of
  texts are described in "Texts". Wherever a condition takes a value, it takes a calculation:
  `where price * 2 > 10`.
- A `-` after a value or after `)` always subtracts, also in `a -2`; elsewhere
  it can only be the sign directly in front of a written number, so `-price` and
  `- 2` are a `bad query`.
- An operation (`+`, `-`, `*`, `/`, `&`) works out its left side, then its right side even if the left is
  missing, then itself. A missing value on either side makes it missing.
  Otherwise, for `+`, `-`, `*` and `/`, if its left value is a text, the error is `not a number: <text>`,
  for example `not a number: Ann`; otherwise the same goes for its right value.
  After that, dividing by zero, in whatever form the zero comes (`0`,
  `0.00`, `amount - amount`), is no error: the outcome is a missing value, and
  the query goes on.

### Texts

- `a & b` puts two values together as one text: `name & " from " & city`.
  It binds weaker than `+` and `-`, so `"No. " & n + 1` adds first, and
  stronger than the comparison signs. It goes from left to right.
- `upper(x)` and `lower(x)` change all letters to capital or small letters,
  even if the text gets longer: `ß` becomes `SS`.
- `length(x)` is the number of characters, a number.
- `x` can be any calculation: `upper(name & city)`.
- All four also take numbers. A number is then used as the text that a result
  would show for it: with `3.50` in `price`, `price & "x"` is `3.5x` and
  `length(price)` is `3`.
- What `&`, `upper` and `lower` give is always a text, even if it looks like a
  number: `1 & 2` is the text `12`, and `(1 & 2) + 1` is the error
  `not a number: 12`.
- A missing value makes all four missing (see "Missing values").

### Conditions

`from people | where age > 30 and not (city = "Oslo" or city is missing)`

A condition is one of these:

- a comparison `<value> <sign> <value>`, with the signs `=`, `!=`, `<`, `<=`,
  `>` and `>=`
- `<value> is missing` or `<value> is not missing`
- `not <condition>`
- `<condition> and <condition>`, `<condition> or <condition>`
- `(<condition>)`

`not` binds strongest, then `and`, then `or`: `not a = 1 and b = 2` means
`(not a = 1) and b = 2`.

A condition is always either true or false, and `not` turns one into the other:
where `age > 30` is false for whatever reason (also a missing `age`),
`not age > 30` is true.

The left side of `and` and `or` is worked out first. If it already decides the
outcome, the right side is not worked out for this row, so no value in it can
cause an error. Names are checked on both sides in any case.

A condition is not a value: it cannot be compared, calculated with or used in
`let`.

### Grouping

`from people | group city, job: count() as n, average(age) as mean`

After the `:` stand one or more aggregations, separated by commas, each with
`as` and a name:

- `count()`: the number of rows
- `sum(<column>)` and `average(<column>)`
- `min(<column>)` and `max(<column>)`: the first and last value in the order of
  `<`, so texts are allowed

The new table has the columns before the `:`, then one per aggregation, in the
order written. It has one row for each different combination of values in the
group columns, in the order in which the combinations first appear. For telling
combinations apart, missing is a value like any other.

A text in a column for `sum` or `average` is the error `not a number: <text>`.

### Turning values into columns

`from sales | pivot quarter: sum(amount)`

With the columns `shop, quarter, amount` this gives `shop,Q1,Q2`. The
calculation is one of `count()`, `sum(<column>)`, `average(<column>)`,
`min(<column>)` and `max(<column>)`, as in "Grouping" but without `as`.

First, rows whose `<column>` is missing are dropped. The columns not named in
the stage stay, in their order; the rest of the stage makes one row for each
different combination of their values, in order of first appearance, missing
being a value like any other. If no columns stay, all remaining rows form one
combination; without any, there is no row.

Then follows one column for each different value of `<column>`, smallest first,
named with the value as a result shows it, before any quotes are added. Its
cells hold the calculation over the rows with this combination and this value;
without such rows the cell is missing, also for `count()`.

A text in the column for `sum` or `average` is the error `not a number: <text>`,
but not in a dropped row. Two columns of the same name are the error
`duplicate column <name>`, also when two different values are shown alike
(`1.001` and `1.002`, the number `7` and the text `"7"`, or `a` and `A`).

### Joining

`from people | join towns on city = town`

`<table>` is a table defined above. `<left>` is a column of the rows so far,
`<right>` a column of the named table. Each row so far is combined with every
row of the named table for which `<left> = <right>` is true, compared as `where`
compares them. A row without a partner disappears.

The new table has the columns so far, then the columns of the named table in
their order, but without `<right>`. The rows follow the order of the rows so
far; the partners of one row follow their order in the named table.

The names are looked up in the order written: the table (`unknown table`),
`<left>`, `<right>` (both `unknown column` if their table does not have them).

### Appending

`from january | append february | sort day`

`<table>` is a table defined above; otherwise the error is `unknown table`. It
may be the one the rows came from. All its rows follow below the rows so far,
both in their old order. No row is merged or dropped, also if rows are equal.

Columns belong together when they have the same name, wherever they stand in the
two tables. The columns so far come first and keep their order and spelling.
Columns that only the named table has follow on the right, in its order. Where a
row comes from a table without a certain column, its cell there is missing. So
`a,b` with the row `1,2`, followed by `append` of a table `b,c` with the row
`3,4`, gives:

```
a,b,c
1,2,
,3,4
```

### Saving

```
from people | where age >= 18 | save adults
from adults | select name
```

`save <name>` keeps the result of a query as a table that all queries below can
use like any other table. It can only be the last stage; anywhere else it is a
`bad query`. A query that ends with it prints nothing at all, not even the empty
line. The saved table holds the columns and rows as they are at that point, and
does not change when the tables it came from are replaced later.

If a table with this name already exists, the saved table takes its place, even
when the query itself reads the old one:
`from people | first 10 | save people`.

### Errors

These rules hold for every query and every stage.

- A malformed query is a `bad query`, whatever else is wrong.
- Otherwise the query runs stage by stage from the left, and each stage is
  finished for all rows before the next one starts. The first error found is
  reported and ends the query.
- Within a stage, all names are checked first, from left to right as the query
  writes them, even when there are no rows.
- No stage of any kind may produce a table in which two columns have the same
  name: that is the error `duplicate column <name>`. To find `<name>`, go through
  the columns the stage would produce from left to right; it is the first whose
  name already stands further left, shown as this second column shows it. Within
  a stage this error comes after all errors about unknown names and before all
  errors about values.
- Only then are values worked with: row by row from the top, in the order in
  which the rows came into the stage, and within a row from left to right as the
  query writes it. An error in a value is thus reported only if a row really
  leads to it.
- A query with an error prints its error line and nothing else, and has no other
  effect. The queries below it run as if it were not there; only the exit code
  remembers it.

Calculations can cause errors in values; whatever else makes one possible must
follow the rules above too.

### Missing values

An empty cell is a missing value. So is `""` in a query, and every text that
comes out with no characters. These rules hold everywhere:

- A comparison with a missing value on either side or both is false, also with
  `!=`.
- Anything worked out from single values is missing as soon as one of them is
  missing, whatever the others are, and is then no error.
- Anything worked out over many rows leaves missing values out. If no value
  remains, the outcome is missing.
- Wherever rows or values are put in order, missing ones come last, in either
  direction.
- A missing value prints as nothing: `Cy,,Oslo`.

Whatever summarises rows or works out new values must follow the rules above.
`count()` counts rows, so also those with missing values.

### Output

- A column name is shown as written where the column was created (for an input
  column, in its table), however the query writes it. A message shows an unknown
  name as the query writes it.
- Each query that does not end in `save` or in an error prints column names, then rows, joined by `,`, or
  then an empty line. A query with an error prints
  `error line <n>: <message>`, counting all input lines from 1, then an empty
  line. Texts are printed as written, numbers as "Numbers in results" says.
- A column name or cell of a result is put in double quotes if it contains a
  comma or a double quote, or starts or ends with a space; each double quote
  inside is then written twice. So the text `Oslo, "old" town` prints as
  `"Oslo, ""old"" town"`. Everything else prints without quotes, and a missing
  value still prints as nothing. Error lines never add quotes.
- Messages: `bad query` (malformed), `unknown table <name>`,
  `unknown column <name>`, `unknown value <name>`, `duplicate column <name>`,
  `not a number: <text>`.
  "Errors" above says which one is reported.
- Exit code: 2 for bad arguments, else 1 after any error, otherwise 0.

### Numbers in results

Every number shown anywhere in a result, wherever it comes from (also one copied
from an input table), is rounded to at most 2 decimals. A number exactly in the
middle is rounded away from zero. Zeros at the end of the decimals, a `.`
without decimals and needless zeros in front are left out, and zero never has a
minus sign.

| number | shown |
| --- | --- |
| `3.50` | `3.5` |
| `1.005` | `1.01` |
| `-1.005` | `-1.01` |
| `007` | `7` |
| `12.00` | `12` |
| `-0.001` | `0` |

Rounding is only for showing. Everything that compares, sorts or works with a
number uses its exact value, without any loss, also in later stages. So `1.001`
and `1.002` both show as `1` but are not equal.

## Choices made where the requirements are silent

- Only the small-letter spelling is a word of the language, so `From` or
  `SELECT` can be a name.
- A word of the language used as a name in a query is a `bad query`.
- A rename creates the column's new name, so it is shown as the rename writes
  it: `rename name as Name` changes the heading to `Name`.
- What `let` puts into a column keeps its kind: after `let x = "7"`, `x` holds
  a text, equal to `"7"` and not to `7`.
- A character, as `length` counts them, is a Unicode code point. `upper` and
  `lower` change letters as Python's `str.upper` and `str.lower` do.
- A row whose only printed value is missing prints as an empty line.
- A column name that `pivot` makes from a value is a name like any other, so
  case does not count in it. A query can only mention it if it has the form of
  a name and is no word of the language.
- A table without any column, as `pivot` gives it if no columns stay and no
  rows remain, prints an empty line for its column names.
- A line is a table header only if it is exactly `table <name>`; any other line
  outside a table is a query.

## Code layout

| File | Holds |
| --- | --- |
| `main.py` | reading the input, reading tables, printing answers |
| `arguments.py` | reading the values given on the command line |
| `query.py` | parsing and running one query |
| `syntax.py` | tokens, names, values and the words of the language |
| `values.py` | numbers, texts, missing values, column and `$` values, how they compare and are shown |
| `calculations.py` | reading and working out calculations |
| `conditions.py` | reading and working out the conditions of `where` |
| `comparisons.py` | what the comparisons and `is missing` mean |
| `precedence.py` | ordering operations, functions and parentheses while reading |
| `aggregations.py` | reading and working out what `group` and `pivot` compute over rows |
| `stages.py` | one class per stage, listed in `STAGES` |
| `table.py` | `Name`, `Table`, `QueryError` and finding a table |

Tables hold unquoted input cells as exact text, and quoted input cells and
worked-out cells as keys (see `values.Cell`), so read every cell with `cell_key` or `show_cell`; round only
when printing. Work
with numbers as the `Fraction` in their key, never as `float` or `Decimal`
arithmetic, which lose digits. A stage that works out numbers must keep them
exact for later stages, also those like 1/3 that no cell text can hold, by
storing their key in the cell.

Read every name the user chooses into `Name`; comparing plain strings would
make case count.

In `apply`, bind every value to the incoming table before reading any row, then
read row by row (see "Errors"). Never change the incoming table or its lists:
it may be one that later queries read.

`Table` refuses two columns of the same name. A stage that makes new columns and
also reads values must call `check_distinct_columns` after binding and before
reading the first row, so that this error goes before errors in values.

`save` puts the table itself into the tables, not a copy, which is safe only
because nothing changes a table. Its `apply` returns None, so its `parse` must
refuse any stage behind it.

To add an operation or a function of a calculation, list it in `OPERATIONS` or
`TEXT_FUNCTIONS` in `calculations.py`, and add the word of a function to
`RESERVED_WORDS`.

To add a stage, write a class with `parse` and `apply(table, tables)` in
`stages.py`, list it
in `STAGES`, and add its words to `RESERVED_WORDS` in `syntax.py`.
