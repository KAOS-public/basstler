"""The rooms, their bookings, their blocks and the waiting requests, kept in memory."""

from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace

from errors import Refused

DAY = 1440  # minutes
WEEK = 7 * DAY  # week 0 starts at the beginning of day 0


@dataclass(frozen=True)
class Request:
    """Who wants which room, and when. As it stands, a waiting request; `number` counts among those."""

    number: int
    room: str
    start: int
    end: int
    person: str
    people: int


@dataclass(frozen=True)
class Block:
    """A time (start, up to end) in which a room is closed."""

    room: str
    start: int
    end: int


def overlaps(start, end, spans):
    """Whether the time from `start` up to `end` shares a minute with one of the spans (from, up to)."""
    return any(start < until and since < end for since, until in spans)


def _outside(room, entries):
    """The entries (number -> something with a `room`) of all other rooms, in the same order."""
    return {number: entry for number, entry in entries.items() if entry.room != room}


@dataclass(frozen=True)
class Booking(Request):
    """A request that holds its time; `number` counts among the bookings."""

    series: int | None = None  # the series it was booked in, if any

    def kept_out(self, gap):
        """The time (from, up to) that this booking and the gap around it keep other bookings out of."""
        return self.start - gap, self.end + gap


class Schedule:
    def __init__(self):
        self._rooms = {}  # name -> seats
        self._gaps = {}  # name -> minutes to keep free between bookings; 0 if not set
        self._quotas = []  # (person, minutes a week); pairs, as a person may be any JSON value, also a list
        self._bookings = {}
        self._last_number = 0  # of the bookings
        self._last_series = 0
        self._blocks = {}  # number -> Block, only those that have not ended
        self._last_block = 0
        self._waiting = {}  # number -> Request, the lowest number first
        self._last_waiting = 0
        self._changes = []  # (kind, booking) of the running command, not yet sent
        self._sent = []  # (kind, booking as it was then), oldest first
        self._hours = (0, DAY)  # open and close, in minutes from the beginning of a day

    def set_hours(self, opening, closing):
        """Set the opening hours of every day. Bookings that already exist stay."""
        self._hours = (opening, closing)

    def _check_hours(self, start, end):
        """Refuse a time that does not lie within the opening hours of one day. Call it wherever a booking gets a time."""
        opening, closing = self._open_time(start // DAY)
        if start < opening or end > closing:
            raise Refused("outside_hours")

    def _open_time(self, day):
        """The time (from, up to) within which bookings of this day must lie. `free` and `_check_hours` both use it."""
        opening, closing = self._hours
        return day * DAY + opening, day * DAY + closing

    def _taken_times(self, room, moving=None):
        """The times (from, up to) that the bookings of the room and their gaps keep other bookings out of.

        The booking numbered `moving` keeps nothing out. `free` and `_check_place` both use it.
        """
        found = self.bookings(room)  # refuses an unknown room
        gap = self._gaps.get(room, 0)
        return [b.kept_out(gap) for b in found if b.number != moving]

    def _block_times(self, room):
        """The times (from, up to) for which the room is blocked. `free` and `_check_place` both use it."""
        return [(b.start, b.end) for b in self._blocks.values() if b.room == room]

    def free(self, room, day):
        """The longest stretches (from, up to) of a day in which the room takes any booking, the earliest first."""
        closed = sorted(self._taken_times(room) + self._block_times(room))
        since, closing = self._open_time(day)
        stretches = []
        for start, end in closed:
            stretches.append((since, min(start, closing)))
            since = max(since, end)
        stretches.append((since, closing))
        return [(start, end) for start, end in stretches if start < end]

    def set_gap(self, room, minutes):
        """Set the gap between bookings of a room. Bookings that already exist stay."""
        self._check_room(room)
        self._gaps[room] = minutes

    def set_quota(self, person, minutes):
        """Set how many minutes a person can have booked in a week, `None` for no limit. Existing bookings stay."""
        others = [(name, limit) for name, limit in self._quotas if name != person]
        self._quotas = others + [(person, minutes)]

    def _check_quota(self, person, start, end, moving=None):
        """Refuse a time that gives the person more minutes in its week than the quota allows.

        The booking numbered `moving` does not count.
        """
        quota = next((limit for name, limit in self._quotas if name == person), None)
        if quota is not None and end - start + self._booked_minutes(person, start // WEEK, moving) > quota:
            raise Refused("over_quota")

    def _booked_minutes(self, person, week, moving):
        found = (b for b in self._bookings.values() if b.person == person and b.number != moving)
        return sum(b.end - b.start for b in found if b.start // WEEK == week)

    def add_room(self, room, seats):
        if room in self._rooms:
            raise Refused("exists")
        self._rooms[room] = seats

    def remove_room(self, room):
        """Cancel the bookings of a room, end its waiting requests and blocks, and forget the room."""
        for booking in self.bookings(room):  # refuses an unknown room
            self.cancel(booking.number)
        self._waiting = _outside(room, self._waiting)
        self._blocks = _outside(room, self._blocks)
        self._gaps.pop(room, None)
        del self._rooms[room]

    def rooms(self):
        """Every room as (name, seats), the fewest seats first, then by name."""
        return sorted(self._rooms.items(), key=lambda item: (item[1], str(item[0])))

    def book(self, room, start, end, person, people, series=None):
        """Book the room and return the number of the new booking."""
        self._check_place(room, start, end, person, people)
        self._last_number += 1
        self._store("booked", Booking(self._last_number, room, start, end, person, people, series))
        return self._last_number

    def book_or_wait(self, room, start, end, person, people):
        """Like `book`, but a taken time makes a waiting request. Return ("booking" or "waiting", its number)."""
        try:
            return "booking", self.book(room, start, end, person, people)
        except Refused as refusal:
            if refusal.code != "taken":
                raise
        self._last_waiting += 1
        self._waiting[self._last_waiting] = Request(self._last_waiting, room, start, end, person, people)
        return "waiting", self._last_waiting

    def serve_waiting(self):
        """Try every waiting request once, in the order of their numbers, and book those that can be."""
        for request in list(self._waiting.values()):
            with suppress(Refused):  # it keeps waiting
                self.book(request.room, request.start, request.end, request.person, request.people)
                del self._waiting[request.number]

    def waiting(self, room):
        """The waiting requests for a room, the lowest number first."""
        self._check_room(room)
        return [request for request in self._waiting.values() if request.room == room]

    def cancel_waiting(self, number):
        # only an integer names a request: `true` must not name request 1
        if type(number) is not int or number not in self._waiting:
            raise Refused("unknown_waiting")
        del self._waiting[number]

    def book_series(self, room, start, end, person, people, *, every, times):
        """Book the same time `times` times, `every` days apart. Return the series number and the booking numbers."""
        series = self._last_series + 1
        step = every * DAY
        with self._all_or_nothing():
            shifts = range(0, times * step, step)
            numbers = [self.book(room, start + shift, end + shift, person, people, series) for shift in shifts]
        self._last_series = series
        return series, numbers

    @contextmanager
    def _all_or_nothing(self):
        """Undo all bookings made within, and their messages, if one of them is refused."""
        saved = dict(self._bookings), self._last_number, list(self._changes)
        try:
            yield
        except Refused:
            self._bookings, self._last_number, self._changes = saved
            raise

    def move(self, number, room, start, end):
        """Give a booking a new room and time; its number, person and people stay."""
        self._check_room(room)  # an unknown room is reported before an unknown booking
        booking = self._find(number)
        self._check_place(room, start, end, booking.person, booking.people, moving=number)
        self._store("moved", replace(booking, room=room, start=start, end=end))

    def cancel(self, number):
        booking = self._find(number)
        del self._bookings[number]
        self._changes.append(("cancelled", booking))

    def cancel_series(self, series):
        """Cancel the bookings that are left of a series and return how many there were."""
        # only an integer names a series: `null` must not match the bookings that are in none, nor `true` series 1
        found = [b.number for b in self._bookings.values() if type(series) is int and b.series == series]
        if not found:
            raise Refused("unknown_series")
        for number in found:
            self.cancel(number)
        return len(found)

    def block(self, room, start, end):
        """Close the room for a time, cancel the bookings that overlap it and return the number of the block."""
        for booking in self.bookings(room):  # refuses an unknown room
            if overlaps(start, end, [(booking.start, booking.end)]):
                self.cancel(booking.number)
        self._last_block += 1
        self._blocks[self._last_block] = Block(room, start, end)
        return self._last_block

    def unblock(self, number):
        # only an integer names a block: `true` must not name block 1
        if type(number) is not int or number not in self._blocks:
            raise Refused("unknown_block")
        del self._blocks[number]

    def _store(self, kind, booking):
        """Create or replace a booking and note the message about it."""
        self._bookings[booking.number] = booking
        self._changes.append((kind, booking))

    def deliver(self):
        """Send the messages of the command that just ran, in the order of the booking numbers."""
        self._sent += sorted(self._changes, key=lambda change: change[1].number)
        self._changes.clear()

    def messages(self, person):
        """The messages sent to a person as (kind, booking), oldest first."""
        return [(kind, booking) for kind, booking in self._sent if booking.person == person]

    def _find(self, number):
        if number not in self._bookings:
            raise Refused("unknown_booking")
        return self._bookings[number]

    def _check_place(self, room, start, end, person, people, moving=None):
        """Refuse a room and time that cannot take a booking. The booking numbered `moving` is no obstacle."""
        self._check_room(room)
        if people > self._rooms[room]:
            raise Refused("too_small")
        self._check_hours(start, end)
        if overlaps(start, end, self._block_times(room)):
            raise Refused("blocked")
        self._check_quota(person, start, end, moving)
        if overlaps(start, end, self._taken_times(room, moving)):
            raise Refused("taken")

    def _check_room(self, room):
        if room not in self._rooms:
            raise Refused("unknown_room")

    def bookings(self, room):
        """The bookings of a room, the earliest first."""
        self._check_room(room)
        found = (b for b in self._bookings.values() if b.room == room)
        return sorted(found, key=lambda b: b.start)
