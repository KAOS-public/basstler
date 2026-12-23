"""The blocks: times for which a room is closed, for repairs."""
from dataclasses import dataclass

from numbered import Numbered


@dataclass(frozen=True)
class Block:
    block: int
    room: str
    start: int
    end: int

    def listed(self):
        """Return the block as the list of its room shows it."""
        return {"block": self.block, "start": self.start, "end": self.end}


class BlockList(Numbered):
    def __init__(self):
        super().__init__("unknown_block")

    def closed(self, room):
        """Return the stretches for which the room is closed."""
        return [(block.start, block.end) for block in self.of_room(room)]
