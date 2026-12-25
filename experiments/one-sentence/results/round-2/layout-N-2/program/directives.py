"""Directives: the lines that start with `.` and a letter.

The directive table maps each name to a reader of its argument. A reader takes
the argument, empty if there is none, and returns the block that the directive
stands for, or None if the argument is missing, unwanted or not allowed. It
raises BadName if what should be a name is none.
"""

import re

from align import ALIGNMENTS
from blocks import (
    AlignmentChange,
    BlockEnd,
    Box,
    Columns,
    Contents,
    NextColumn,
    NoteDefinition,
    NumberingChange,
    Quote,
    Rule,
    ValueChange,
    Verbatim,
)
from errors import TextError
from names import BadName, key_of
from table import Table

# `.` in the first column and a letter; the name runs to the next blank.
DIRECTIVE = re.compile(r"\.([A-Za-z][^ \t]*)(.*)")
# The numbers that `.columns` takes.
COLUMN_COUNTS = ("2", "3", "4")
# The deepest level that `.toc` lists, by its argument; all without one.
CONTENTS_DEPTHS = {"": 3, "1": 1, "2": 2, "3": 3}
# What `.numbering` takes, and whether it numbers the headings.
NUMBERING_SWITCHES = {"on": True, "off": False}


def without_argument(block_class):
    """Return a reader for a directive that takes no argument."""

    def read(argument):
        return None if argument else block_class()

    return read


def read_alignment(argument):
    align = ALIGNMENTS.get(argument)
    return None if align is None else AlignmentChange(align)


def read_columns(argument):
    return Columns(int(argument)) if argument in COLUMN_COUNTS else None


def read_contents(argument):
    deepest = CONTENTS_DEPTHS.get(argument)
    return None if deepest is None else Contents(deepest)


def read_note(argument):
    name, _, text = argument.partition(" ")
    return NoteDefinition(key_of(name), name, text) if text else None


def read_numbering(argument):
    on = NUMBERING_SWITCHES.get(argument)
    return None if on is None else NumberingChange(on)


def read_set(argument):
    name, _, value = argument.partition(" ")
    return ValueChange(key_of(name), value) if value else None


DIRECTIVES = {
    "align": read_alignment,
    "box": Box,  # any argument is a title, none is no title
    "columns": read_columns,
    "end": without_argument(BlockEnd),
    "next": without_argument(NextColumn),
    "note": read_note,
    "numbering": read_numbering,
    "quote": Quote,  # any argument is an author, none is no author
    "rule": without_argument(Rule),
    "set": read_set,
    "table": without_argument(Table),
    "toc": read_contents,
    "verbatim": without_argument(Verbatim),
}


def is_directive(line):
    return DIRECTIVE.fullmatch(line) is not None


def read_directive(line, number):
    """Return the block of the directive in `line`, the `number`th line."""
    name, rest = DIRECTIVE.fullmatch(line).groups()
    if name not in DIRECTIVES:
        raise TextError(number, f"unknown directive: .{name}")
    try:
        block = DIRECTIVES[name](" ".join(rest.split()))
    except BadName as error:
        raise TextError(number, f"bad name: {error}")
    if block is None:
        raise TextError(number, f"bad argument: .{name}")
    return block
