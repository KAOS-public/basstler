"""What a room is, and which rooms are in each other's way."""

from typing import NamedTuple


class Room(NamedTuple):
    name: str
    seats: int
    gap: int = 0
    """Minutes that must lie between two bookings, for cleaning."""
    parts: frozenset = frozenset()
    """The names of the rooms a joined room consists of; else empty."""

    def units(self):
        """Return the names of the unjoined rooms whose space this one uses."""
        return self.parts or {self.name}

    def used_by_booking(self):
        """Return the names of the rooms a booking of this room counts for."""
        return {self.name, *self.parts}

    def in_way_of(self, other):
        """Say whether using one of the two rooms uses space of the other."""
        return not self.units().isdisjoint(other.units())
