"""Takes the lines of a directive whose lines are not read as usual."""

from directives import End
from errors import TextError


def as_written(line, line_number):
    return line


def lines_to_end(numbered_lines, opening_number, name, prepare=as_written):
    """Yield the lines up to the closing .end, without blanks at their ends.

    The lines are taken from the iterator of numbers and lines, the closing one
    included. Every line is prepared, with its number, before it is looked at.
    Without a closing line, a TextError names the opening one and the
    directive.
    """
    for number, line in numbered_lines:
        written = prepare(line, number).rstrip()
        if written == End.name:
            return
        yield written
    raise TextError(opening_number, f"not closed: {name}")
