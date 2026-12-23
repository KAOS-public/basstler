"""Reads the lines of verbatim text."""

from directives import Verbatim
from raw_lines import lines_to_end

# What is printed for a tab.
TAB = " " * 4


def read_verbatim_lines(numbered_lines, opening_number):
    """Return the printed forms of the lines up to the closing .end."""
    lines = lines_to_end(numbered_lines, opening_number, Verbatim.name)
    return [line.replace("\t", TAB) for line in lines]
