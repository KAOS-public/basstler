"""Runs an input script: table definitions and queries, one line at a time."""

import re

from errors import QueryError
from query import parse_query
from quoting import quoted_if_needed
from tables import Table, name_key, read_row, split_cells
from tokens import NAME_PATTERN
from values import shown_key, shown_name

TABLE_START = re.compile(rf"table\s+({NAME_PATTERN})")


def numbered_lines(source):
    """Yields (line number, stripped line) for every line that is not blank."""
    for number, line in enumerate(source, start=1):
        text = line.strip()
        if text:
            yield number, text


def read_table(lines):
    """Consumes the header, the rows and the closing `end` of a table."""
    _, header = next(lines)
    rows = []
    for _, text in lines:
        if text == "end":
            break
        rows.append(read_row(text))
    return Table(split_cells(header), rows)


def format_line(texts):
    return ",".join(map(quoted_if_needed, texts))


def format_table(table):
    header = format_line(map(shown_name, table.columns))
    return [header, *(format_line(map(shown_key, row)) for row in table.rows)]


def answer(number, text, tables, settings):
    """Returns the output lines of one query and whether it succeeded.

    A query that saves its result has no output lines at all.
    """
    try:
        result = parse_query(text, settings).run(tables)
    except QueryError as error:
        return [f"error line {number}: {error}", ""], False
    if result is None:
        return [], True
    return [*format_table(result), ""], True


def run_script(source, output, settings):
    """Writes the answers to all queries in `source`; returns the exit code."""
    tables = {}
    exit_code = 0
    lines = numbered_lines(source)
    for number, text in lines:
        table_start = TABLE_START.fullmatch(text)
        if table_start:
            tables[name_key(table_start[1])] = read_table(lines)
            continue
        answer_lines, succeeded = answer(number, text, tables, settings)
        output.writelines(f"{line}\n" for line in answer_lines)
        if not succeeded:
            exit_code = 1
    return exit_code
