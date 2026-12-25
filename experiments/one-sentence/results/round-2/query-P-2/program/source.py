"""Splits the input into table definitions and query lines."""

from dataclasses import dataclass

from lexis import SPACES, is_name, row_cells, tokenize
from table import Table
from values import cell_key, quoted_key


@dataclass(frozen=True)
class TableDefinition:
    name: str
    table: Table


@dataclass(frozen=True)
class QueryLine:
    number: int
    text: str


def read_items(text):
    """Yields table definitions and query lines in the order they appear."""
    lines = _filled_lines(text)
    for number, line in lines:
        if _starts_table(line):
            yield _read_table(tokenize(line)[1], lines)
        else:
            yield QueryLine(number, line)


def _filled_lines(text):
    """Yields (line number, stripped line) for every line that is not blank."""
    for number, line in enumerate(text.split("\n"), start=1):
        stripped = line.strip(SPACES)
        if stripped:
            yield number, stripped


def _starts_table(line):
    words = tokenize(line)
    return len(words) == 2 and words[0] == "table" and is_name(words[1])


def _read_table(name, lines):
    """Consumes the header, the rows and the closing `end` from the lines."""
    _, header = next(lines)
    rows = []
    for _, line in lines:
        if line == "end":
            break
        rows.append(_row_keys(line))
    return TableDefinition(name, Table(_column_names(header), rows))


def _row_keys(line):
    return [
        cell_key(plain) if quoted is None else quoted_key(quoted)
        for quoted, plain in row_cells(line)
    ]


def _column_names(line):
    """Returns the names of a header; quotes mean nothing there."""
    return [cell.strip(SPACES) for cell in line.split(",")]
