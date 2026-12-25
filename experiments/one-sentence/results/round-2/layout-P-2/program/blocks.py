"""The open blocks of a text, their settings and the errors of a text.

A block is everything from the directive that opens it to its ".end". The text
as a whole is the outermost block, which no ".end" closes. A part is the list
of printed lines of one paragraph, list, block and the like. A verbatim block
differs from the others: its lines are not read for any meaning, and no empty
lines are put between them. A block of columns has its content in several
columns, which are filled one after the other. The lines of a table are not
read for any meaning either; each of its parts is a row.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace

from alignment import left
from columns import column_width, side_by_side
from heading_numbers import HeadingCounts
from tables import column_widths, columns_of, table_lines

# The fewest characters a block or list item may leave for its text.
MINIMUM_ROOM = 8


@dataclass
class Layout:
    """The settings for printing the text from the current line on."""

    width: int
    # How paragraphs are aligned: one of the functions in ALIGNMENTS.
    align: Callable = left
    # The values of names, by key. Blocks share this dictionary until one of
    # them sets a value, so it is replaced and never changed.
    values: dict = field(default_factory=dict)
    # Whether headings get a number before their title.
    number_headings: bool = False


class TextError(Exception):
    """A wrong line of the text, described in the words shown to the user."""

    def __init__(self, line_number, problem, subject=None):
        words = [f"line {line_number}", problem, subject]
        super().__init__(": ".join(word for word in words if word))


def check_room(line_number, room):
    """Raise TextError if there is too little room for text."""
    if room < MINIMUM_ROOM:
        raise TextError(line_number, "too narrow")


def join_parts(parts):
    """Return the lines of the parts, with one empty line between them.

    Parts without lines are left out.
    """
    lines = []
    for part in filter(None, parts):
        if lines:
            lines.append("")
        lines.extend(part)
    return lines


def join_lines(parts):
    """Return the lines of the parts, one directly after the other."""
    return [line for part in parts for line in part]


@dataclass
class Block:
    """A block that has not ended yet."""

    layout: Layout
    name: str = ""
    first_line: int = 0
    # Turns the lines of the content into the printed lines of the block.
    frame: Callable | None = None
    verbatim: bool = False
    parts: list = field(default_factory=list)

    def next_column(self, line_number):
        """Go on to the next column, which only a block of columns has."""
        raise TextError(line_number, "no columns here")

    def printed(self):
        """Return the printed lines of the block once it has ended."""
        join = join_lines if self.verbatim else join_parts
        return self.frame(join(self.parts))


@dataclass
class ColumnBlock(Block):
    """A block of columns; its parts are those of the current column.

    The width of its layout is that of one column.
    """

    count: int = 2
    # The printed lines of the columns before the current one.
    earlier: list = field(default_factory=list)

    def next_column(self, line_number):
        """Finish the current column; the settings stay as they are."""
        if len(self.earlier) + 1 == self.count:
            raise TextError(line_number, "too many columns")
        self.earlier.append(join_parts(self.parts))
        self.parts = []

    def printed(self):
        """Return the columns next to each other."""
        columns = [*self.earlier, join_parts(self.parts)]
        return side_by_side(columns, self.layout.width)


class TableBlock(Block):
    """A table; its parts are the rows, each a list of cells."""

    def printed(self):
        """Return the lines of the table, fitted into the width."""
        columns = columns_of(self.parts)
        widths = column_widths(columns, self.layout.width)
        if widths is None:
            raise TextError(self.first_line, "too narrow")
        return table_lines(columns, widths)


class OpenBlocks:
    """The blocks around the current line, from the whole text inwards."""

    def __init__(self, layout, contents, notes):
        self._blocks = [Block(layout)]
        # The notes of the whole text, whichever block they are written in.
        self.notes = notes
        # The headings of the whole text, for its table of contents.
        self.contents = contents
        # The headings laid out so far, in the order of their lines.
        self.headings = []
        # Counts the numbered headings, whichever block they are in.
        self.heading_counts = HeadingCounts()

    @property
    def layout(self):
        """The settings of the innermost block, which directives may change."""
        return self._blocks[-1].layout

    @property
    def verbatim(self):
        """Tell whether the lines of the innermost block are kept as written."""
        return self._blocks[-1].verbatim

    @property
    def in_table(self):
        """Tell whether the lines of the innermost block are table rows."""
        return isinstance(self._blocks[-1], TableBlock)

    def add(self, part):
        """Put a part at the end of the innermost block."""
        self._blocks[-1].parts.append(part)

    def open(self, name, line_number, narrowing, frame):
        """Start a block whose content is narrower by the given amount.

        It starts with a copy of the settings around it, so what changes inside
        is undone when it is closed.
        """
        layout = self._inner_layout(line_number, self.layout.width - narrowing)
        self._blocks.append(Block(layout, name, line_number, frame))

    def open_columns(self, name, line_number, count):
        """Start a block of columns, with settings of its own like open."""
        width = column_width(count, self.layout.width)
        layout = self._inner_layout(line_number, width)
        block = ColumnBlock(layout, name, line_number, count=count)
        self._blocks.append(block)

    def _inner_layout(self, line_number, width):
        """Return a copy of the current settings with the smaller width."""
        check_room(line_number, width)
        return replace(self.layout, width=width)

    def open_verbatim(self, name, line_number):
        """Start a block whose lines are printed as they are added."""
        block = Block(self.layout, name, line_number, list, verbatim=True)
        self._blocks.append(block)

    def open_table(self, name, line_number):
        """Start a table, which has the settings around it."""
        self._blocks.append(TableBlock(self.layout, name, line_number))

    def next_column(self, line_number):
        """Go on to the next column of the innermost block."""
        self._blocks[-1].next_column(line_number)

    def close(self, line_number):
        """End the innermost block and add it to the block around it."""
        if len(self._blocks) == 1:
            raise TextError(line_number, "nothing to end")
        block = self._blocks.pop()
        self.add(block.printed())

    def finish(self):
        """Return the parts of the whole text; every block must be closed."""
        innermost = self._blocks[-1]
        if len(self._blocks) > 1:
            raise TextError(innermost.first_line, "not closed", innermost.name)
        return innermost.parts
