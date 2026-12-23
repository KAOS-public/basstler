"""Read tables and queries from standard input and print the answers."""
import sys

from arguments import BadArguments, parse_arguments
from errors import QueryError
from query import run_query
from quoting import split_row, written
from table import Table
from tokens import is_name, name_key
from values import cell_value, shown, text_value


def numbered_lines(stream):
    """Yield (number, stripped line) for every line that is not blank."""
    for number, line in enumerate(stream, start=1):
        if line.strip():
            yield number, line.strip()


def table_name(line):
    """The name defined by a `table <name>` line, or None for other lines."""
    words = line.split()
    if len(words) == 2 and words[0] == "table" and is_name(words[1]):
        return words[1]
    return None


def split_names(line):
    """The column names of a header line; they are never quoted."""
    return [name.strip() for name in line.split(",")]


def row_values(line):
    """The values of a table row; a quoted cell is a text, whatever it holds."""
    return [
        text_value(text) if quoted else cell_value(text)
        for text, quoted in split_row(line)
    ]


def read_table(lines):
    """Consume the header, the rows and the closing `end` of a table."""
    _, header = next(lines)
    rows = []
    for _, line in lines:
        if line == "end":
            break
        rows.append(row_values(line))
    return Table(split_names(header), rows)


def format_table(table):
    rows = [[shown(cell) for cell in row] for row in table.rows]
    return [",".join(map(written, cells)) for cells in [table.columns, *rows]]


def answer(number, line, tables, values):
    """Return the lines to print for a query and whether it succeeded.

    What is printed ends with an empty line; a saved result prints nothing.
    """
    try:
        result = run_query(line, tables, values)
    except QueryError as error:
        return [f"error line {number}: {error}", ""], False
    if result is None:
        return [], True
    return [*format_table(result), ""], True


def run(stream, output, values):
    """Process the whole input and return the exit code."""
    tables = {}
    exit_code = 0
    lines = numbered_lines(stream)
    for number, line in lines:
        name = table_name(line)
        if name is not None:
            tables[name_key(name)] = read_table(lines)
            continue
        printed, succeeded = answer(number, line, tables, values)
        output.writelines(f"{text}\n" for text in printed)
        if not succeeded:
            exit_code = 1
    return exit_code


def main(arguments, stream, output):
    """Run with the values the arguments set and return the exit code."""
    try:
        values = parse_arguments(arguments)
    except BadArguments:
        output.write("error: bad arguments\n")
        return 2
    return run(stream, output, values)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], sys.stdin, sys.stdout))
