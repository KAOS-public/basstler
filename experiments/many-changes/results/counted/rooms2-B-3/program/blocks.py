"""The times for which rooms are closed, for repairs."""

from entry import Slot


class Block(Slot):
    def listing(self):
        return {"block": self.number, "start": self.start, "end": self.end}
