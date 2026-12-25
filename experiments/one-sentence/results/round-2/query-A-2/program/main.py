"""Reads tables and queries from standard input and prints the answers."""

import re
import sys

from arguments import BadArguments, parse_arguments
from errors import QueryError
from lexer import NAME
from query import run_query
from table import Table, name_key
from values import TEXT, Text, quoted, shown, unquoted

TABLE_START = re.compile(rf"table\s+({NAME.pattern})")
# A cell of a row, up to the comma behind it. It counts as quoted only if
# nothing but spaces follows its closing quote; else its quotes are ordinary.
CELL = re.compile(rf"\s*(?:(?P<quoted>{TEXT.pattern})\s*(?=,|$)|(?P<plain>[^,]*))")


def numbered_lines(source):
    """Yields the lines that are not blank, stripped, with their numbers."""
    for number, line in enumerate(source, start=1):
        if line.strip():
            yield number, line.strip()


def split_names(line):
    """Splits the line of column names; these are never quoted."""
    return [name.strip() for name in line.split(",")]


def read_cell(found):
    """Returns the cell that a match of CELL holds."""
    if found["quoted"] is None:
        return found["plain"].strip()
    return Text(unquoted(found["quoted"]))


def split_cells(line):
    """Splits a row at its commas, except those inside quoted cells."""
    cells = []
    start = 0
    while start <= len(line):
        found = CELL.match(line, start)
        cells.append(read_cell(found))
        start = found.end() + 1  # behind the comma
    return cells


def read_table(lines):
    """Reads what follows a `table` line, up to and including its `end`."""
    _, header = next(lines)
    rows = []
    for _, line in lines:
        if line == "end":
            break
        rows.append(split_cells(line))
    return Table(split_names(header), rows)


def format_table(table):
    """Returns the lines of a result, with the empty line that ends it."""
    lines = [table.columns, *table.rows]
    written = [",".join(quoted(shown(cell)) for cell in cells) for cells in lines]
    return [*written, ""]


def answer(number, line, tables, values):
    """Returns the lines to print for a query and whether it succeeded."""
    try:
        table = run_query(line, tables, values)
    except QueryError as error:
        return [f"error line {number}: {error}", ""], False
    printed = [] if table is None else format_table(table)
    return printed, True


def run(source, output, values):
    """Handles all of the input and returns the exit code."""
    tables = {}
    exit_code = 0
    lines = numbered_lines(source)
    for number, line in lines:
        start = TABLE_START.fullmatch(line)
        if start:
            tables[name_key(start[1])] = read_table(lines)
            continue
        printed, succeeded = answer(number, line, tables, values)
        output.writelines(f"{text}\n" for text in printed)
        if not succeeded:
            exit_code = 1
    return exit_code


def main(arguments):
    """Runs the program with these arguments and returns the exit code."""
    try:
        values = parse_arguments(arguments)
    except BadArguments:
        print("error: bad arguments")
        return 2
    return run(sys.stdin, sys.stdout, values)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
