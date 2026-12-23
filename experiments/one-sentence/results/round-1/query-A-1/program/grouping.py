"""The `group` stage: one row for each combination of values in some columns.

A summary is a Table -> (rows -> value) function, so that its column name is
looked up once, when the stage runs, even if the table has no rows.

`sum`, `average`, `min` and `max` pass over missing values; if a group has no
other value in the column, their result is missing.
"""
from fractions import Fraction

from calculations import require_numbers
from errors import BadQuery
from table import Table, split_into_groups
from tokens import Tokens, parse_list
from values import MISSING


def total(values):
    require_numbers(values)
    return 0, sum((number for _, number in values), Fraction(0))


def average(values):
    return 0, total(values)[1] / len(values)


# Each takes the values of one group, at least one and none of them missing.
COLUMN_FUNCTIONS = {
    "sum": total,
    "average": average,
    "min": min,
    "max": max,
}


def row_count(table):
    return lambda rows: (0, Fraction(len(rows)))


def column_summary(function, name):
    def bind(table):
        index = table.column_index(name)

        def summary_of(rows):
            values = [row[index] for row in rows if row[index] is not MISSING]
            return function(values) if values else MISSING

        return summary_of

    return bind


def parse_summary(tokens):
    """`count()` or `<function>(<column>)`, as (summary, the columns it names)."""
    word = tokens.take()
    tokens.expect("(")
    names = []
    if word == "count":
        summary = row_count
    elif word in COLUMN_FUNCTIONS:
        names.append(tokens.name())
        summary = column_summary(COLUMN_FUNCTIONS[word], names[0])
    else:
        raise BadQuery()
    tokens.expect(")")
    return summary, names


def parse_named_summary(tokens):
    """`<summary> as <name>`, as (summary, name)."""
    summary, _ = parse_summary(tokens)
    tokens.expect("as")
    return summary, tokens.name()


def group_table(table, names, named_summaries):
    indexes = table.column_indexes(names)
    summaries = [summary(table) for summary, _ in named_summaries]
    columns = [table.columns[i] for i in indexes]
    columns += [name for _, name in named_summaries]
    rows = [
        [*combination, *(summary_of(members) for summary_of in summaries)]
        for combination, members in split_into_groups(table.rows, indexes).items()
    ]
    return Table(columns, rows)


def parse_group(tokens):
    names = parse_list(tokens, Tokens.name)
    tokens.expect(":")
    named_summaries = parse_list(tokens, parse_named_summary)
    return lambda table: group_table(table, names, named_summaries)
