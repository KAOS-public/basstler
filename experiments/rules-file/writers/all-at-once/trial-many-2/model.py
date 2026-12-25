"""What the program keeps in memory."""
import string
from dataclasses import dataclass, field
from datetime import date, timedelta

BOOKED, CANCELLED, IN, OUT = STATUSES = ("booked", "cancelled", "in", "out")
ONE_DAY = timedelta(days=1)
_FOLD = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)


class Refused(Exception):
    """A request that is not carried out; the text is the error."""


def name_key(name):
    """Equal for names that differ only in A-Z against a-z; also sorts them."""
    return name.translate(_FOLD)


def overlap(start, end, other_start, other_end):
    """Whether two runs of nights, each up to but not including its end, meet."""
    return start < other_end and other_start < end


def check_has_nights(start, end):
    if end <= start:
        raise Refused("no nights")


@dataclass
class Room:
    beds: int
    price: int


@dataclass
class Guest:
    name: str
    phone: str | None = None


@dataclass
class Season:
    name: str
    first: date
    last: date
    percent: int


@dataclass
class Extra:
    name: str
    price: int


@dataclass
class Booking:
    room: str
    guest: str  # key into House.guests
    start: date
    end: date
    persons: int = 1
    extra_bed: bool = False
    number: int = 0
    price: int = 0  # per night, kept from the time of booking
    status: str = BOOKED
    paid: int = 0
    fee: int = 0
    extras: list = field(default_factory=list)  # bill lines
    final_lines: list | None = None  # the bill as fixed at check-out

    @property
    def nights(self):
        return (self.end - self.start).days

    def occupies(self, start, end):
        return self.status != CANCELLED and overlap(self.start, self.end, start, end)


class House:
    def __init__(self):
        self.rooms = {}
        self.guests = {}  # by name_key
        self.seasons = {}  # by name_key
        self.extras = {}  # by name_key
        self.bookings = {}  # by number; none is ever removed
        self.closures = []  # (room, start, end)
        self.turned_away = []

    def room(self, room_id):
        if room_id not in self.rooms:
            raise Refused("unknown room")
        return self.rooms[room_id]

    def booking(self, number):
        if number not in self.bookings:
            raise Refused("unknown booking")
        return self.bookings[number]

    def is_occupied(self, room_id, start, end, ignore=0):
        return any(b.room == room_id and b.number != ignore and b.occupies(start, end)
                   for b in self.bookings.values())

    def is_closed(self, room_id, start, end):
        return any(room == room_id and overlap(first, after, start, end)
                   for room, first, after in self.closures)

    def bookings_by_arrival(self):
        return sorted(self.bookings.values(), key=lambda b: (b.start, b.number))
