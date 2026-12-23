"""The things the program keeps."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Room:
    name: str
    seats: int
    parts: tuple = ()  # names of the rooms a joined room consists of
    gap: int = 0

    @property
    def is_joined(self):
        return bool(self.parts)

    @property
    def footprint(self):
        """The simple rooms that using this room occupies."""
        return frozenset(self.parts or (self.name,))


@dataclass(frozen=True)
class Request:
    """A wish for a room at a time: the base of bookings and waiting requests."""

    room: str
    start: int
    end: int
    person: str
    people: int

    @property
    def minutes(self):
        return self.end - self.start


@dataclass(frozen=True)
class Booking(Request):
    number: int = None  # None while it is only proposed
    series: int = None
    confirmed: bool = False

    @property
    def place(self):
        return self.room, self.start, self.end


@dataclass(frozen=True)
class Waiting(Request):
    number: int = None

    def as_booking(self):
        return Booking(self.room, self.start, self.end, self.person, self.people)


@dataclass(frozen=True)
class Block:
    number: int
    room: str
    start: int
    end: int
