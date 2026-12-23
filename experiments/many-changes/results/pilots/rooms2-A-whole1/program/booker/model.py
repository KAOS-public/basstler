"""What the program remembers."""

from dataclasses import dataclass, field
from itertools import count

from booker.errors import Refused
from booker.times import DAY


@dataclass
class Room:
    name: str
    seats: int
    parts: frozenset = frozenset()  # empty unless the room is a joined room
    gap: int = 0

    @property
    def units(self):
        """The plain rooms that using this room occupies."""
        return self.parts or frozenset({self.name})


@dataclass
class Booking:
    """A booking, a waiting request, or a place and time still to be checked."""

    room: str
    start: int
    end: int
    person: str
    people: int
    number: int = 0
    confirmed: bool = False

    @property
    def minutes(self):
        return self.end - self.start

    @property
    def place(self):
        return self.room, self.start, self.end

    def details(self):
        """What lists of bookings and waiting requests show besides the number."""
        shown = ("start", "end", "person", "people")
        return {key: getattr(self, key) for key in shown}


@dataclass
class Block:
    number: int
    room: str
    start: int
    end: int


def numbering():
    return count(1)


@dataclass
class State:
    rooms: dict = field(default_factory=dict)  # name -> Room
    bookings: dict = field(default_factory=dict)  # number -> Booking
    waiting: dict = field(default_factory=dict)  # number -> Booking
    blocks: dict = field(default_factory=dict)  # number -> Block
    series: dict = field(default_factory=dict)  # number -> booking numbers
    quotas: dict = field(default_factory=dict)  # person -> minutes per week
    messages: list = field(default_factory=list)  # in the order sent
    open: int = 0
    close: int = DAY
    now: int = 0
    confirm_minutes: int | None = None
    booking_numbers: count = field(default_factory=numbering)
    waiting_numbers: count = field(default_factory=numbering)
    block_numbers: count = field(default_factory=numbering)
    series_numbers: count = field(default_factory=numbering)

    def room(self, name):
        if name not in self.rooms:
            raise Refused("unknown_room")
        return self.rooms[name]

    def in_the_way(self, one, other):
        """Whether two rooms, given by name, are in each other's way."""
        return bool(self.rooms[one].units & self.rooms[other].units)

    def gap_between(self, one, other):
        return max(self.rooms[one].gap, self.rooms[other].gap)

    def sorted_rooms(self):
        """All rooms in the order that every list of rooms has."""
        return sorted(self.rooms.values(), key=lambda r: (-r.seats, r.name))


def numbered(table, number, code):
    """The entry of a table with that number, else the refusal `code`."""
    if type(number) is not int or number not in table:
        raise Refused(code)
    return table[number]


def newest_first(items):
    return sorted(items, key=lambda item: item.number, reverse=True)


def in_room(items, room):
    """The items booked for exactly that room."""
    return [item for item in items if item.room == room]
