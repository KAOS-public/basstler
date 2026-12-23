"""Read directives: lines that start with "." and a letter.

Each directive is described by a function that turns its argument into what
it stands for (a block of the output, a setting or the end of a block), or into
None if the argument is missing, unwanted or not allowed.
"""

import re
from dataclasses import dataclass

from align import ALIGNMENTS
from boxes import Box
from columns import COUNTS, Columns
from layout import BLANKS
from quote import Quote
from table import Table
from toc import LEVELS, Toc
from values import BadName, check_name
from verbatim import Verbatim


class TextError(Exception):
    """A wrong line in the text; the message is the whole line to print."""

    def __init__(self, line_number, message):
        super().__init__(f"line {line_number}: {message}")


@dataclass
class Rule:
    def lines(self, width):
        return ["-" * width]


def parse_rule(argument):
    return None if argument else Rule()


@dataclass
class Align:
    """Sets the alignment of later paragraphs and prints nothing itself."""

    alignment: str


def parse_align(argument):
    return Align(argument) if argument in ALIGNMENTS else None


@dataclass
class Numbering:
    """Turns the numbers of later headings on or off and prints nothing."""

    on: bool


# What may be written behind ".numbering", and whether it turns numbers on.
SWITCHES = {"on": True, "off": False}


def parse_numbering(argument):
    return Numbering(SWITCHES[argument]) if argument in SWITCHES else None


@dataclass
class SetValue:
    """Gives a name its value and prints nothing itself."""

    name: str
    value: str


def parse_set(argument):
    name, _, value = argument.partition(" ")
    return SetValue(check_name(name), value) if value else None


@dataclass
class DefineNote:
    """Gives a label the text of its note and prints nothing itself."""

    label: str
    words: list[str]


def parse_note(argument):
    label, _, text = argument.partition(" ")
    words = text.split()
    return DefineNote(check_name(label), words) if words else None


@dataclass
class End:
    """Closes the innermost open block."""


def parse_end(argument):
    return None if argument else End()


def parse_columns(argument):
    return Columns(int(argument)) if argument in COUNTS else None


@dataclass
class NextColumn:
    """Goes on to the next column of the innermost open block."""


def parse_next(argument):
    return None if argument else NextColumn()


def parse_verbatim(argument):
    return None if argument else Verbatim()


def parse_table(argument):
    return None if argument else Table()


def parse_toc(argument):
    """Without an argument, all levels are listed."""
    level = argument or LEVELS[-1]
    return Toc(int(level)) if level in LEVELS else None


DIRECTIVES = {
    ".rule": parse_rule,
    ".align": parse_align,
    ".numbering": parse_numbering,
    ".box": Box,
    ".set": parse_set,
    ".note": parse_note,
    ".columns": parse_columns,
    ".next": parse_next,
    ".verbatim": parse_verbatim,
    ".table": parse_table,
    ".toc": parse_toc,
    ".quote": Quote,
    ".end": parse_end,
}


def is_directive(line):
    return line.startswith(".") and line[1:2].isalpha()


def split_directive(line):
    """Return the name and the argument of a directive line."""
    name, *words = re.split(f"[{BLANKS}]+", line.rstrip(BLANKS))
    return name, " ".join(words)


def parse_directive(line, line_number):
    """Return what a directive line stands for, or raise TextError."""
    name, argument = split_directive(line)
    if name not in DIRECTIVES:
        raise TextError(line_number, f"unknown directive: {name}")
    try:
        meaning = DIRECTIVES[name](argument)
    except BadName as error:
        raise TextError(line_number, f"bad name: {error}") from None
    if meaning is None:
        raise TextError(line_number, f"bad argument: {name}")
    return meaning
