"""The blocks: parts of the text that hold other parts, up to their ".end"."""

from dataclasses import dataclass, field
from functools import partial
from itertools import zip_longest
from typing import Callable

from shortening import shorten
from tables import table

# What stands between two columns of ".columns".
GAP = " " * 3


@dataclass
class Block:
    """A block that is still open, or the whole text around all blocks."""

    width: int  # The room for the lines inside.
    settings: dict
    name: str = ""
    line_number: int = 0
    # Turns the lines inside into the lines of the block. It takes the lines of
    # each column that was reached, only one list in a block without columns.
    frame: Callable = None
    lines: list = field(default_factory=list)  # Of the current column.
    column_count: int = 1
    earlier_columns: list = field(default_factory=list)

    def add(self, part):
        """Append the lines of a part, an empty line before all but the first.
        """
        if self.lines and part:
            self.lines.append("")
        self.lines.extend(part)

    def has_next_column(self):
        return len(self.earlier_columns) + 1 < self.column_count

    def next_column(self):
        self.earlier_columns.append(self.lines)
        self.lines = []

    def framed(self):
        """Return the lines of the whole block, or None if they cannot fit."""
        return self.frame(*self.earlier_columns, self.lines)


def box(title, width):
    """Return the room inside a box and the function that draws it around."""
    return width - 4, partial(draw_box, title, width), 1


def draw_box(title, width, lines):
    edge = "+" + "-" * (width - 2) + "+"
    top = titled_edge(title, width) if title else edge
    inside = [f"| {line.ljust(width - 4)} |" for line in lines]
    return [top, *inside, edge]


def titled_edge(title, width):
    start = f"+- {shorten(title, width - 5)} "
    return start.ljust(width - 1, "-") + "+"


def quote(author, width):
    """Return the room inside a quote and the function that marks its lines."""
    return width - 2, partial(draw_quote, author, width - 2), 1


def draw_quote(author, room, lines):
    """Return the lines and that of the author, if any, all marked as quoted.

    An author line too long for the room is shortened like any title.
    """
    if author:
        signature = shorten(f"-- {author}", room).rjust(room)
        lines = [*lines, signature]
    return [f"> {line}" if line else ">" for line in lines]


def verbatim(argument, width):
    """Return the room and frame of a verbatim block; it takes no argument.

    Its lines are not laid out, and the frame adds nothing to them.
    """
    return None if argument else (width, list, 1)


def columns(argument, width):
    """Return the room of each column and the function that joins them."""
    if argument not in ("2", "3", "4"):
        return None
    count = int(argument)
    room = (width - len(GAP) * (count - 1)) // count
    return room, partial(side_by_side, room), count


def side_by_side(room, *contents):
    """Return the columns next to each other, all starting on the first line.

    Each is as wide as the room, save for longer lines of a verbatim block.
    No spaces are left at the end of a line.
    """
    rows = zip_longest(*contents, fillvalue="")
    return [GAP.join(cell.ljust(room) for cell in row).rstrip()
            for row in rows]


def as_written(line):
    """Return the printed form of a line inside a verbatim block."""
    return line.rstrip().replace("\t", " " * 4)


# Each block by the directive that starts it. It is called with the argument and
# the width, and returns the room inside, the frame and the number of columns,
# or None if the argument is missing, unwanted or not allowed.
BLOCKS = {".box": box, ".verbatim": verbatim, ".columns": columns,
          ".table": table, ".quote": quote}
