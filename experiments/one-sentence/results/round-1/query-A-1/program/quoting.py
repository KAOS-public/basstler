"""The double quotes around texts, in input rows, queries and results.

Between two double quotes each inner double quote is written twice.
"""
import re

QUOTED = re.compile(r'"[^"]*(?:""[^"]*)*"')
# A quoted cell must fill all of its place up to the next comma; anything else,
# also with an opening quote that is never closed, is read as an ordinary cell.
CELL = re.compile(rf"\s*(?:({QUOTED.pattern})\s*(?=,|$)|([^,]*))")


def unquoted(quoted):
    """The text that stands between the quotes."""
    return quoted[1:-1].replace('""', '"')


def needs_quotes(text):
    return "," in text or '"' in text or text != text.strip(" ")


def written(text):
    """A column name or a cell as results write it."""
    if not needs_quotes(text):
        return text
    doubled = text.replace('"', '""')
    return f'"{doubled}"'


def split_row(line):
    """The cells of a table row, each as (text, whether it stood in quotes)."""
    cells = []
    start = 0
    while start <= len(line):
        match = CELL.match(line, start)
        quoted, plain = match.groups()
        if quoted is None:
            cells.append((plain.strip(), False))
        else:
            cells.append((unquoted(quoted), True))
        start = match.end() + 1  # past the comma
    return cells
