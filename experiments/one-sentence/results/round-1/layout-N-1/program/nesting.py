"""Keep track of the blocks that are open while the text is read."""
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from errors import TextError
from parts import join_lines
from settings import Settings, room_left


@dataclass
class Block:
    """What a directive that starts a block says about it.

    The text inside is margin characters narrower than around the block. It
    may be split into at most columns columns. frame takes the printed lines of
    each column reached, one argument each, and returns those of the block.
    """

    margin: int
    frame: Callable[..., list[str]]
    columns: int = 1


@dataclass
class Level:
    """The whole text or an open block, with what is printed in it so far."""

    settings: Settings
    # The parts of the column that is read.
    parts: list[list[str]] = field(default_factory=list)
    # The printed lines of the columns before it.
    earlier_columns: list[list[str]] = field(default_factory=list)
    # The directive that started the block; the whole text has none.
    opener: str = ""
    line_number: int = 0
    block: Block | None = None


class Nesting:
    """The whole text and, inside each other, the blocks open in it."""

    def __init__(self, settings):
        self.levels = [Level(settings)]

    @property
    def settings(self):
        """The settings at the place that is read."""
        return self.levels[-1].settings

    def add(self, lines):
        self.levels[-1].parts.append(lines)

    def start(self, block, directive):
        width = room_left(
            self.settings.width, block.margin, directive.line_number)
        # A copy, so that changes inside end with the block.
        self.levels.append(Level(
            replace(self.settings, width=width), opener=f".{directive.name}",
            line_number=directive.line_number, block=block))

    def next_column(self, line_number):
        """Go on to the next column of the innermost block."""
        level = self.levels[-1]
        columns = level.block.columns if level.block else 1
        if columns == 1:
            raise TextError(line_number, "no columns here")
        if len(level.earlier_columns) + 1 == columns:
            raise TextError(line_number, "too many columns")
        level.earlier_columns.append(join_lines(level.parts))
        level.parts = []

    def end(self, line_number):
        """Close the innermost block and add it to what surrounds it."""
        if len(self.levels) == 1:
            raise TextError(line_number, "nothing to end")
        level = self.levels.pop()
        self.add(level.block.frame(
            *level.earlier_columns, join_lines(level.parts)))

    @property
    def parts(self):
        """The parts of the whole text, outside all blocks."""
        return self.levels[0].parts

    def unclosed_error(self):
        """Return the error of the outermost block still open, or None."""
        if len(self.levels) == 1:
            return None
        outermost = self.levels[1]
        return TextError(
            outermost.line_number, f"not closed: {outermost.opener}")
