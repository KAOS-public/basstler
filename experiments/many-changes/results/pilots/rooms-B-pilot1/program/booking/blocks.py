"""The times for which a room is closed, for repairs."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Block:
    block: int
    start: int
    end: int

    def overlaps(self, start, end):
        """Whether start to end overlaps it; touching it is not overlapping."""
        return start < self.end and self.start < end
