"""What decides how the blocks of a text are printed."""
from dataclasses import dataclass, field

from errors import TextError
from notes import Notes
from numbering import HeadingCounts
from parse import Heading

# The fewest characters a block or list item may leave for its text.
MIN_ROOM = 8


@dataclass
class Settings:
    """The width, and what directives have set for the blocks after them."""

    width: int
    alignment: str = "left"
    numbering: bool = False
    # Replaced as a whole, never changed: the copy a block gets shares it.
    values: dict[str, str] = field(default_factory=dict)
    # All headings of the whole text, for its table of contents.
    headings: list[Heading] = field(default_factory=list)
    # One for the whole text: the copies blocks get share it, so that notes
    # do not end with a block.
    notes: Notes = field(default_factory=Notes)
    # Shared in the same way: counts do not end with a block either.
    heading_counts: HeadingCounts = field(default_factory=HeadingCounts)


def room_left(width, margin, line_number):
    """Return what a margin leaves of the width for text.

    Raise TextError for the given line if that is too little.
    """
    room = width - margin
    if room < MIN_ROOM:
        raise TextError(line_number, "too narrow")
    return room
