"""Everything the program remembers."""

from dataclasses import dataclass

from booker.errors import require


@dataclass
class Room:
    name: str
    seats: int
    parts: tuple = ()  # names of the rooms a joined room consists of
    gap: int = 0

    @property
    def atoms(self):
        """The real rooms that using this room occupies."""
        return set(self.parts) or {self.name}


@dataclass
class Booking:
    """A booking; also used for a candidate (number 0) and a waiting request."""

    room: str
    start: int
    end: int
    person: str
    people: int
    number: int = 0
    confirmed: bool = False

    @property
    def place(self):
        return self.room, self.start, self.end

    @place.setter
    def place(self, place):
        self.room, self.start, self.end = place

    @property
    def minutes(self):
        return self.end - self.start


@dataclass
class Block:
    number: int
    room: str
    start: int
    end: int


@dataclass
class Message:
    person: str
    kind: str
    booking: int
    room: str
    start: int
    end: int


def _numbered(table, number, code):
    require(isinstance(number, int) and number in table, code)
    return table[number]


class State:
    def __init__(self):
        self.now = 0
        self.hours = (0, 1440)  # open, close
        self.confirm_minutes = None
        self.rooms = {}  # name -> Room
        self.bookings = {}  # number -> Booking
        self.waiting = {}  # number -> Booking
        self.blocks = {}  # number -> Block
        self.series = {}  # number -> booking numbers
        self.quotas = {}  # person -> minutes
        self.messages = []  # in the order sent
        self.next_booking = 1
        self.next_waiting = 1
        self.next_block = 1

    def room(self, name):
        require(name in self.rooms, "unknown_room")
        return self.rooms[name]

    def booking(self, number):
        return _numbered(self.bookings, number, "unknown_booking")

    def waiting_request(self, number):
        return _numbered(self.waiting, number, "unknown_waiting")

    def block(self, number):
        return _numbered(self.blocks, number, "unknown_block")

    def rooms_in_order(self):
        """The order of every list of rooms: most seats first, then by name."""
        return sorted(self.rooms.values(), key=lambda room: (-room.seats, room.name))

    def in_the_way(self, one, other):
        return bool(self.rooms[one].atoms & self.rooms[other].atoms)

    def gap_between(self, one, other):
        return max(self.rooms[one].gap, self.rooms[other].gap)

    def has_started(self, booking):
        return booking.start < self.now

    def minutes_of(self, persons):
        return sum(b.minutes for b in self.bookings.values() if b.person in persons)
