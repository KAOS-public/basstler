"""The times for which rooms are closed, for repairs."""

from typing import NamedTuple

from numbered import NumberedList
from spans import Span


class Block(NamedTuple):
    number: int
    room: str
    start: int
    end: int

    def span(self):
        return Span(self.start, self.end)


class BlockList(NumberedList):
    unknown_error = "unknown_block"

    def add(self, room, start, end):
        """Close the room for this time and return the new block."""
        return self._add_numbered(Block, room, start, end)

    def spans_in(self, room):
        """Return the times the room is closed, in no promised order."""
        return [block.span() for block in self.in_room(room)]
