"""Reads and prints directives.

Every directive has a reader, which turns its argument into the block that it
stands for, or into None if the argument is not allowed. A reader of a
directive that takes a name raises a BadName for a wrong one.
"""

from dataclasses import dataclass, field
from typing import ClassVar

from align import ALIGNERS
from errors import BadName, TextError
from headings import UNDERLINES
from names import check_name


@dataclass(frozen=True)
class Rule:
    """A line across the whole width."""


@dataclass(frozen=True)
class Align:
    """Sets how the paragraphs after it are printed."""

    alignment: str  # A name in ALIGNERS.


@dataclass(frozen=True)
class HeadingNumbering:
    """Sets whether the headings after it carry numbers."""

    on: bool


@dataclass(frozen=True)
class Toc:
    """A table of contents: a list of the headings of the whole text."""

    deepest: int  # The highest level of the headings that are listed.
    # Every Heading of the text, in the order of their lines.
    headings: list = field(default_factory=list)


@dataclass(frozen=True)
class Set:
    """Gives a name a value for the lines after it."""

    name: str  # As written.
    value: str


@dataclass(frozen=True)
class Note:
    """Defines the note that has a label."""

    label: str  # A name, as written.
    text: str


@dataclass(frozen=True)
class Block:
    """A directive with content: the lines up to its .end."""

    name: ClassVar[str]  # The directive that starts it.

    def content_width(self, width):
        """Return the room for its content if its own room is the width."""
        raise NotImplementedError


@dataclass(frozen=True)
class Marked(Block):
    """A block with marks beside its content that take some of the width."""

    margin: ClassVar[int]  # The width that the marks take.

    def content_width(self, width):
        return width - self.margin


@dataclass(frozen=True)
class Box(Marked):
    """A frame around its content."""

    name = ".box"
    margin: ClassVar[int] = 4  # The width that the frame takes.
    title: str  # Empty for a box without a title.
    blocks: list = field(default_factory=list)


@dataclass(frozen=True)
class Quote(Marked):
    """Quoted text, marked at the start of every line."""

    name = ".quote"
    margin: ClassVar[int] = 2  # The width that the marks take.
    author: str  # Empty for a quote without an author.
    blocks: list = field(default_factory=list)


@dataclass(frozen=True)
class Columns(Block):
    """Columns side by side, all of the same width."""

    name = ".columns"
    gap: ClassVar[int] = 3  # The spaces between two columns.
    count: int
    # The blocks of all columns, with a NextColumn between two columns.
    blocks: list = field(default_factory=list)

    def content_width(self, width):
        """Return the width of each column."""
        return (width - self.gap * (self.count - 1)) // self.count


@dataclass(frozen=True)
class NextColumn:
    """Goes on to the next column of the innermost open block."""

    name: ClassVar[str] = ".next"  # The directive that does so.


@dataclass(frozen=True)
class Verbatim:
    """A directive with lines that are printed as they are written.

    It is not a Block: nothing in its lines has a meaning.
    """

    name: ClassVar[str] = ".verbatim"  # The directive that starts it.
    lines: list = field(default_factory=list)  # As they are to be printed.


@dataclass(frozen=True)
class Table:
    """A directive with rows of cells up to its .end.

    It is not a Block: its lines are rows, whatever they look like.
    """

    name: ClassVar[str] = ".table"  # The directive that starts it.
    rows: list = field(default_factory=list)  # Each the list of its cells.


@dataclass(frozen=True)
class End:
    """Closes the innermost open block."""

    name: ClassVar[str] = ".end"  # The directive that does so.


def read_rule(argument):
    return None if argument else Rule()


def read_align(argument):
    return Align(argument) if argument in ALIGNERS else None


def read_numbering(argument):
    switches = {"on": True, "off": False}
    if argument not in switches:
        return None
    return HeadingNumbering(switches[argument])


def read_toc(argument):
    if not argument:
        return Toc(max(UNDERLINES))
    levels = {str(level): level for level in UNDERLINES}
    return Toc(levels[argument]) if argument in levels else None


def read_named(argument, directive):
    """Return the directive of a name and the text after it, or None."""
    name, _, text = argument.partition(" ")
    if not text:
        return None
    check_name(name)
    return directive(name, text)


def read_set(argument):
    return read_named(argument, Set)


def read_note(argument):
    return read_named(argument, Note)


def read_box(argument):
    return Box(argument)


def read_quote(argument):
    return Quote(argument)


def read_columns(argument):
    return Columns(int(argument)) if argument in ("2", "3", "4") else None


def read_next(argument):
    return None if argument else NextColumn()


def read_verbatim(argument):
    return None if argument else Verbatim()


def read_table(argument):
    return None if argument else Table()


def read_end(argument):
    return None if argument else End()


# The reader of each directive by its name.
READERS = {
    ".rule": read_rule,
    ".align": read_align,
    ".set": read_set,
    ".note": read_note,
    ".numbering": read_numbering,
    ".toc": read_toc,
    Box.name: read_box,
    Quote.name: read_quote,
    Columns.name: read_columns,
    NextColumn.name: read_next,
    Verbatim.name: read_verbatim,
    Table.name: read_table,
    End.name: read_end,
}


def read_directive(line, line_number):
    """Return the block of the directive that the line is.

    A line that is ordinary text gives None; a wrong directive raises a
    TextError.
    """
    if not is_directive(line):
        return None
    name, *words = line.split()
    if name not in READERS:
        raise TextError(line_number, f"unknown directive: {name}")
    try:
        block = READERS[name](" ".join(words))
    except BadName as error:
        raise TextError(line_number, f"bad name: {error}") from error
    if block is None:
        raise TextError(line_number, f"bad argument: {name}")
    return block


def is_directive(line):
    return line.startswith(".") and line[1:2].isalpha()


def rule_lines(width):
    """Return the printed lines of a rule."""
    return ["-" * width]
