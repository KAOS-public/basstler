"""The blocks of a text; each knows the lines it is printed as at a width."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import zip_longest
from typing import ClassVar

from align import align_left
from fill import fill_words, shorten

# One to three `#` in the first column, at least one blank, at least one word.
HEADING = re.compile(r"(#{1,3})[ \t]+([^ \t].*)")
# The character of the line below a title; level 3 has no such line.
UNDERLINES = {1: "=", 2: "-"}
# 0, 2 or 4 spaces, `-` or `+`, at least one blank, at least one word.
ITEM = re.compile(r"((?:  ){0,2})([-+])[ \t]+([^ \t].*)")
# The mark of an item that is numbered.
NUMBERED_MARK = "+"
# The spaces between two columns.
COLUMN_GAP = 3


def stack_parts(parts):
    """Return the lines of the parts, one empty line between two parts.

    A part without lines is left out, so it leaves no empty line.
    """
    lines = []
    for part in filter(None, parts):
        if lines:
            lines.append("")
        lines.extend(part)
    return lines


def indent_of(level):
    """Return the spaces before what is of this level: two for each below 1."""
    return "  " * (level - 1)


def hang(marker, words, width):
    """Return the words filled behind `marker`, in lines of at most `width`.

    Further lines start under the first word.
    """
    first, *further = fill_words(words, width - len(marker))
    indent = " " * len(marker)
    return [marker + first] + [indent + line for line in further]


def print_parts(parts, width):
    """Return the lines of the parts, each printed at `width`."""
    return stack_parts(part.printed(width) for part in parts)


@dataclass
class Block:
    """A part that runs up to its `.end` and holds parts of its own.

    A subclass names the directive that starts it and the characters of its
    width that are not left for its parts, or else has its own `inner_width`.
    """

    directive: ClassVar[str]
    margin: ClassVar[int]
    parts: list = field(default_factory=list, kw_only=True)

    def inner_width(self, width):
        return width - self.margin

    def fits(self, width):
        """Tell at its `.end` whether the content fits into this `width`."""
        return True

    def content(self, width):
        """Return the lines of the parts in a block of this `width`."""
        return print_parts(self.parts, self.inner_width(width))


@dataclass
class Box(Block):
    directive: ClassVar[str] = ".box"
    margin: ClassVar[int] = 4
    title: str = ""

    def edge(self, width):
        return "+" + "-" * (width - 2) + "+"

    def top(self, width):
        if not self.title:
            return self.edge(width)
        # `+- ` before the title, a space and the `+` after it.
        start = f"+- {shorten(self.title, width - 5)} "
        return start + "-" * (width - len(start) - 1) + "+"

    def printed(self, width):
        inner = self.inner_width(width)
        body = [f"| {line.ljust(inner)} |" for line in self.content(width)]
        return [self.top(width), *body, self.edge(width)]


@dataclass
class Quote(Block):
    """Quoted text with `> ` before every line; the author, if any, is last."""

    directive: ClassVar[str] = ".quote"
    margin: ClassVar[int] = 2
    author: str = ""

    def signature(self, room):
        """Return the line that names the author, at the right of `room`."""
        return shorten(f"-- {self.author}", room).rjust(room)

    def printed(self, width):
        lines = self.content(width)
        if self.author:
            lines.append(self.signature(self.inner_width(width)))
        # An empty line keeps no space after its `>`.
        return [f"> {line}".rstrip(" ") for line in lines]


@dataclass
class Columns(Block):
    """`count` columns side by side; its `parts` are those of the first one."""

    directive: ClassVar[str] = ".columns"
    count: int

    def __post_init__(self):
        # The parts of each column reached so far.
        self.columns = [self.parts]

    def is_at_last_column(self):
        return len(self.columns) == self.count

    def start_column(self):
        """Return the list for the parts of the next column."""
        self.columns.append([])
        return self.columns[-1]

    def inner_width(self, width):
        """Return the width of each column."""
        return (width - COLUMN_GAP * (self.count - 1)) // self.count

    def printed(self, width):
        inner = self.inner_width(width)
        columns = [print_parts(parts, inner) for parts in self.columns]
        # Columns never reached are left out: they are the last ones and
        # empty, and no line ends in a space.
        gap = " " * COLUMN_GAP
        return [
            gap.join(cell.ljust(inner) for cell in row).rstrip(" ")
            for row in zip_longest(*columns, fillvalue="")
        ]


@dataclass
class Unframed(Block):
    """A block that adds nothing to what its parts print at its full width."""

    margin: ClassVar[int] = 0

    def printed(self, width):
        return self.content(width)


@dataclass
class Verbatim(Unframed):
    """Its only part, if it has lines, is their VerbatimText."""

    directive: ClassVar[str] = ".verbatim"


@dataclass
class VerbatimText:
    """Lines printed as written; each stays on one line."""

    lines: list

    def printed(self, width):
        return [shorten(line, width) for line in self.lines]


@dataclass
class BlockEnd:
    """Not printed: ends the innermost open block."""


@dataclass
class NextColumn:
    """Not printed: goes on to the next column of the innermost open block."""


@dataclass
class SourceLine:
    """The words of one line of the text; `number` tells which line it is."""

    number: int
    words: list


@dataclass
class Filled:
    """Ordinary text: the words of its lines are filled into new lines."""

    lines: list

    @property
    def words(self):
        return [word for line in self.lines for word in line.words]

    @property
    def line_number(self):
        return self.lines[0].number


@dataclass
class Paragraph(Filled):
    align: Callable = align_left

    def printed(self, width):
        return self.align(fill_words(self.words, width), width)


@dataclass
class AlignmentChange:
    """Not printed: sets how the paragraphs after it are aligned."""

    align: Callable


@dataclass
class ValueChange:
    """Not printed: gives a name a value for the lines after it."""

    key: str
    value: str


@dataclass
class NoteDefinition:
    """Not printed: gives a label the text of its note."""

    key: str
    # The label as written.
    name: str
    text: str


@dataclass
class NumberingChange:
    """Not printed: sets whether the headings after it are numbered."""

    on: bool


@dataclass
class Heading:
    level: int
    title: str
    # Which line of the text it is.
    line_number: int

    @property
    def entry(self):
        """Return the line that stands for it in a list of headings."""
        return indent_of(self.level) + self.title

    def printed(self, width):
        title = shorten(self.title, width)
        if self.level not in UNDERLINES:
            return [title]
        return [title, UNDERLINES[self.level] * len(title)]


@dataclass
class Contents:
    """The table of contents: one line for each heading up to level `deepest`.
    """

    deepest: int
    # All headings of the text in the order of their lines. The list is shared
    # and still grows after this block is read, so it is only used to print.
    headings: list = field(default_factory=list)

    def printed(self, width):
        return [
            shorten(heading.entry, width)
            for heading in self.headings
            if heading.level <= self.deepest
        ]


@dataclass
class ListItem(Filled):
    level: int
    numbered: bool
    # Set by the list of a numbered item.
    number: int = None

    @property
    def marker(self):
        sign = f"{self.number}. " if self.numbered else "- "
        return indent_of(self.level) + sign

    def text_room(self, width):
        return width - len(self.marker)

    def printed(self, width):
        return hang(self.marker, self.words, width)


def number_items(items):
    """Give each numbered item of one list its number.

    Numbering goes on from the last numbered item of the same level, unless an
    item of a higher level (less indentation) stands between them.
    """
    last_numbers = {}  # by level
    for item in items:
        last_numbers = {
            level: number
            for level, number in last_numbers.items()
            if level <= item.level
        }
        if item.numbered:
            item.number = last_numbers.get(item.level, 0) + 1
            last_numbers[item.level] = item.number


@dataclass
class ItemList:
    items: list

    def __post_init__(self):
        number_items(self.items)

    def printed(self, width):
        return [line for item in self.items for line in item.printed(width)]


@dataclass
class Rule:
    def printed(self, width):
        return ["-" * width]


def read_verbatim(lines):
    """Return the text of the lines inside a verbatim block.

    Blanks at the end are dropped first; each tab left becomes four spaces.
    """
    return VerbatimText(
        [line.rstrip(" \t").replace("\t", " " * 4) for line in lines]
    )


def read_heading(line, line_number):
    """Return the heading that `line` is, or None if it is ordinary text.

    `line_number` tells which line of the text it is.
    """
    match = HEADING.fullmatch(line)
    if match is None:
        return None
    marks, words = match.groups()
    return Heading(len(marks), " ".join(words.split()), line_number)


def read_item(line, line_number):
    """Return the list item that `line` starts, if any.

    `line_number` tells which line of the text it is.
    """
    match = ITEM.fullmatch(line)
    if match is None:
        return None
    indentation, mark, words = match.groups()
    return ListItem(
        lines=[SourceLine(line_number, words.split())],
        level=len(indentation) // 2 + 1,
        numbered=mark == NUMBERED_MARK,
    )
