"""Read tables and queries from standard input and print the answers."""

import re
import sys

from arguments import read_values
from query import run_query
from syntax import is_name
from table import Name, QueryError, Table
from values import QUOTED_PATTERN, quote_if_needed, show_cell, text_key, unquote

# One cell of a row, up to the comma behind it or the end of the line. Only a
# double quote at its start makes it a quoted one.
_CELL = re.compile(rf"\s*(?:({QUOTED_PATTERN})\s*|([^,]*))")


def numbered_lines(stream):
    """Yield (number, stripped line) for every line that is not blank."""
    for number, line in enumerate(stream, start=1):
        if line.strip():
            yield number, line.strip()


def table_name_in(line):
    """Return the name if the line starts a table, otherwise None."""
    words = line.split()
    if len(words) == 2 and words[0] == "table" and is_name(words[1]):
        return Name(words[1])
    return None


def read_cell(quoted, plain):
    """Return the cell for what stands between two commas of a row."""
    # A quoted cell is stored as a key, so that it stays a text, also `"12"`.
    return plain.strip() if quoted is None else text_key(unquote(quoted))


def read_row(line):
    cells = []
    start = 0
    # A comma at the very end still has a cell, an empty one, behind it.
    while start <= len(line):
        match = _CELL.match(line, start)
        cells.append(read_cell(*match.groups()))
        start = match.end() + 1
    return cells


def read_table(lines):
    """Consume the header, the rows and the `end` of a table."""
    _, header = next(lines)
    rows = []
    for _, line in lines:
        if line == "end":
            break
        rows.append(read_row(line))
    columns = [Name(column.strip()) for column in header.split(",")]
    return Table(columns, rows)


def format_table(table):
    rows = [[show_cell(cell) for cell in row] for row in table.rows]
    lines = [map(quote_if_needed, texts) for texts in [table.columns, *rows]]
    return "".join(",".join(texts) + "\n" for texts in lines)


def format_answer(table):
    """Return what a query that succeeded prints, given what it returned."""
    # A query that saved its result prints nothing, not even the empty line.
    return "" if table is None else format_table(table) + "\n"


def answer_queries(stream, out, values):
    """Answer every query in the stream and return the exit code."""
    tables = {}
    exit_code = 0
    lines = numbered_lines(stream)
    for number, line in lines:
        name = table_name_in(line)
        if name is not None:
            tables[name] = read_table(lines)
            continue
        try:
            answer = format_answer(run_query(line, tables, values))
        except QueryError as error:
            answer = f"error line {number}: {error}\n\n"
            exit_code = 1
        out.write(answer)
    return exit_code


def main(arguments, stream, out):
    """Run the program and return its exit code."""
    values = read_values(arguments)
    if values is None:
        out.write("error: bad arguments\n")
        return 2
    return answer_queries(stream, out, values)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], sys.stdin, sys.stdout))
