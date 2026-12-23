"""The `pivot` stage: a column out of every value of a column."""
from grouping import parse_summary
from table import Table, split_into_groups
from values import MISSING, shown


def pivot_cells(rows, index, values, summary_of):
    """One cell for each of `values`: the summary of the rows that have it."""
    cells = split_into_groups(rows, [index])
    return [
        summary_of(cells[(value,)]) if (value,) in cells else MISSING
        for value in values
    ]


def pivot_table(table, name, summary, summary_names):
    index = table.column_index(name)
    kept = table.other_indexes([index, *table.column_indexes(summary_names)])
    summary_of = summary(table)
    present = [row for row in table.rows if row[index] is not MISSING]
    values = sorted({row[index] for row in present})
    columns = [table.columns[i] for i in kept] + [shown(value) for value in values]
    rows = [
        [*combination, *pivot_cells(members, index, values, summary_of)]
        for combination, members in split_into_groups(present, kept).items()
    ]
    return Table(columns, rows)


def parse_pivot(tokens):
    """`<column>: <calculation>`."""
    name = tokens.name()
    tokens.expect(":")
    summary, summary_names = parse_summary(tokens)
    return lambda table: pivot_table(table, name, summary, summary_names)
