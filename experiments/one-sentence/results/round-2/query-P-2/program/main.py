"""Entry point: reads tables and queries from stdin and prints the results."""

import os
import sys

from arguments import given_values
from display import printed_line, shown, shown_name
from errors import QueryError
from query import run_query
from source import TableDefinition, read_items
from table import put_table


def main(arguments):
    _pass_bytes_through(sys.stdin, sys.stdout)
    given = given_values([_as_read(argument) for argument in arguments])
    if given is None:
        sys.stdout.write("error: bad arguments\n")
        return 2
    return run(sys.stdin.read(), given, sys.stdout)


def run(text, given, out):
    """Answers every query in the text; returns the exit code."""
    tables = {}
    exit_code = 0
    for item in read_items(text):
        if isinstance(item, TableDefinition):
            put_table(tables, item.name, item.table)
        elif not _answer(item, tables, given, out):
            exit_code = 1
    return exit_code


def _answer(query_line, tables, given, out):
    """Prints an error or the result, if any; returns whether it succeeded."""
    try:
        result = run_query(query_line.text, tables, given)
    except QueryError as error:
        out.write(f"error line {query_line.number}: {error}\n\n")
        return False
    if result is not None:
        _print_table(result, out)
    return True


def _print_table(table, out):
    out.write(printed_line(map(shown_name, table.columns)) + "\n")
    for row in table.rows:
        out.write(printed_line(map(shown, row)) + "\n")
    out.write("\n")


def _as_read(argument):
    """Returns the argument as its bytes would be read from the input."""
    return os.fsencode(argument).decode("utf-8", errors="surrogateescape")


def _pass_bytes_through(*streams):
    """Keeps the bytes of texts, whatever the locale says about encodings."""
    for stream in streams:
        stream.reconfigure(encoding="utf-8", errors="surrogateescape")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
