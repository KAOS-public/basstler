"""Everything the program remembers."""

from contextlib import contextmanager
from dataclasses import dataclass, replace

from refusal import Refused

MINUTES_PER_DAY = 1440
MINUTES_PER_WEEK = 7 * MINUTES_PER_DAY


@dataclass(frozen=True)
class Hours:
    """The opening hours of every day, in minutes from the beginning of the day."""

    open: int
    close: int

    def on(self, day):
        """The start and end of these hours on a day."""
        day_start = day * MINUTES_PER_DAY
        return day_start + self.open, day_start + self.close

    def cover(self, start, end):
        """Whether the span lies within these hours of one day, the day in which it starts."""
        opening, closing = self.on(start // MINUTES_PER_DAY)
        return opening <= start and end <= closing


@dataclass(frozen=True)
class Room:
    name: str
    seats: int
    gap: int = 0
    """The minutes that must be free between a new or moved booking and every other booking in the room's way."""
    parts: frozenset = frozenset()
    """The names of the rooms that a joined room consists of; empty for any other room."""

    @property
    def space(self):
        """The names of the rooms whose floor this room takes up."""
        return self.parts or frozenset([self.name])

    def in_the_way_of(self, other):
        """Whether using one of the two rooms uses (some of) the other."""
        return bool(self.space & other.space)

    def seats_enough(self, people):
        return people <= self.seats


def overlaps_any(start, end, spans):
    """Whether the time from `start` up to `end` shares a minute with any of the (start, end) spans."""
    return any(start < span_end and span_start < end for span_start, span_end in spans)


def _outside(room, numbered):
    """Those of the things by their numbers that are not of the room, in the same order."""
    return {number: thing for number, thing in numbered.items() if thing.room != room}


def _renamed(claim, person, name):
    """The booking or request, under `name` if it is of `person`."""
    return replace(claim, person=name) if claim.person == person else claim


def _all_renamed(numbered, person, name):
    """The bookings or requests by their numbers after the renaming, in the same order."""
    return {number: _renamed(claim, person, name) for number, claim in numbered.items()}


@dataclass(frozen=True)
class Block:
    """A time from `start` to `end` in which a room is closed, under a number."""

    number: int
    room: str
    start: int
    end: int


@dataclass(frozen=True)
class Claim:
    """A room for a person and their people from `start` to `end`, under a number: what bookings and requests share."""

    number: int
    room: str
    start: int
    end: int
    person: str
    people: int


@dataclass(frozen=True)
class Request(Claim):
    """A waiting request: a booking that is made as soon as the rules allow it."""


@dataclass(frozen=True)
class Booking(Claim):
    series: int | None = None
    """The number of the series the booking was made in; it stays when the booking changes."""
    confirmed: bool = False
    """Whether the booking was confirmed since it got its present place and time."""

    @property
    def place(self):
        """The place and time: what a confirmation is given for."""
        return self.room, self.start, self.end

    @property
    def minutes(self):
        return self.end - self.start

    @property
    def day(self):
        return self.start // MINUTES_PER_DAY

    @property
    def week(self):
        return self.start // MINUTES_PER_WEEK


@dataclass(frozen=True)
class Message:
    """What the person of a booking is told: what happened, and the booking as it is afterwards (or was last)."""

    kind: str
    booking: Booking


class Store:
    def __init__(self):
        self._now = 0
        """The present time, which only goes forward."""
        self._rooms = {}
        self._bookings = {}
        self._next_number = 1
        self._next_series = 1
        self._waiting = {}
        """The waiting requests by their numbers, in the order of the numbers."""
        self._next_waiting = 1
        self._blocks = {}
        """The blocks that have not ended, by their numbers, in the order of the numbers."""
        self._next_block = 1
        self._hours = Hours(0, MINUTES_PER_DAY)
        self._messages = []
        self._unsent = []
        self._quotas = []
        """(person, minutes) pairs. A list, because a person can be any JSON value, also one that cannot be a key."""
        self._confirm_minutes = None
        """A booking that is not confirmed is cancelled when it starts less than this from now; None: never."""

    @property
    def now(self):
        return self._now

    def set_now(self, time):
        """Move the present time forward to `time`, end the waiting requests that have started by then and cancel
        the bookings that were not confirmed in time."""
        self._now = time
        self._waiting = {number: r for number, r in self._waiting.items() if not self._has_started(r)}
        self._cancel_unconfirmed()

    def set_confirm(self, minutes):
        """Set how long before its start a booking must be confirmed, None for not at all, and return what was
        valid until now. Nothing is cancelled before the time is told again."""
        before, self._confirm_minutes = self._confirm_minutes, minutes
        return before

    def confirm(self, number):
        booking = self._booking_to_change(number)
        self._bookings[number] = replace(booking, confirmed=True)  # not through `_put`: no message

    def _cancel_unconfirmed(self):
        if self._confirm_minutes is None:
            return
        deadline = self._now + self._confirm_minutes
        for booking in list(self._bookings.values()):
            if not booking.confirmed and not self._has_started(booking) and booking.start < deadline:
                self._end(booking)

    def _has_started(self, claim):
        """Whether the time of a booking, request or block began before now."""
        return claim.start < self._now

    def _check_past(self, claim):
        """Nothing is put to a time that starts before now, and a booking that started before now is not changed."""
        if self._has_started(claim):
            raise Refused("past")

    def set_quota(self, person, minutes):
        """Set the minutes a person can have booked in one week, None for no limit, and return those valid until now.
        Bookings that exist stay."""
        before = self._quota_of(person)
        self._quotas = [(p, m) for p, m in self._quotas if p != person] + [(person, minutes)]
        return before

    def _quota_of(self, person):
        return next((minutes for p, minutes in self._quotas if p == person), None)

    def _check_quota(self, booking):
        """Every command that puts a booking to a time, new or moved, must pass this."""
        quota = self._quota_of(booking.person)
        if quota is None:
            return
        others = sum(b.minutes for b in self._bookings.values()
                     if b.number != booking.number and b.person == booking.person and b.week == booking.week)
        if others + booking.minutes > quota:
            raise Refused("over_quota")

    def rename_person(self, person, name):
        """Give all that is kept under `person` to `name`, without a message. Whatever is kept by person must be
        renamed here."""
        self._rename_quota(person, name)
        self._bookings = _all_renamed(self._bookings, person, name)  # not through `_put`: no message
        self._waiting = _all_renamed(self._waiting, person, name)
        # The one list of all messages stays in the order of sending, also for two persons who become one.
        self._messages = [replace(m, booking=_renamed(m.booking, person, name)) for m in self._messages]

    def _rename_quota(self, person, name):
        """The quota of `name` stays; only when it has none does that of `person` count."""
        kept = self._quota_of(name)
        quota = self._quota_of(person) if kept is None else kept
        self._quotas = [(p, m) for p, m in self._quotas if p not in (person, name)] + [(name, quota)]

    def set_hours(self, hours):
        """Set the opening hours and return those valid until now. Bookings that exist stay."""
        before, self._hours = self._hours, hours
        return before

    def _check_hours(self, booking):
        """Every command that puts a booking to a time, new or moved, must pass this."""
        if not self._hours.cover(booking.start, booking.end):
            raise Refused("outside_hours")

    def add_room(self, name, seats):
        self._add(Room(name, seats))

    def join(self, name, parts):
        """Add a room that consists of the rooms named in `parts`, none of which may be a joined room itself."""
        if any(part in self._rooms and self._rooms[part].parts for part in parts):
            raise Refused("bad_value")
        for part in parts:
            self._check_room(part)
        seats = sum(self._rooms[part].seats for part in parts)
        self._add(Room(name, seats, parts=frozenset(parts)))

    def _add(self, room):
        if room.name in self._rooms:
            raise Refused("exists")
        self._rooms[room.name] = room

    def remove_room(self, room):
        """Remove a room, and with it every joined room that it is a part of."""
        self._check_room(room)
        joined = [other.name for other in self._rooms.values() if room in other.parts]
        for name in [room, *joined]:
            self._remove_one_room(name)

    def _remove_one_room(self, room):
        """Remove a room with all it holds: cancel its bookings, end its waiting requests and blocks."""
        for booking in self.bookings_in(room):
            if self._has_started(booking):
                del self._bookings[booking.number]  # without a message
            else:
                self._end(booking)
        self._waiting = _outside(room, self._waiting)
        self._blocks = _outside(room, self._blocks)
        del self._rooms[room]

    def set_gap(self, room, gap):
        """Set the gap of a room and return the one valid until now. Bookings that exist stay."""
        self._check_room(room)
        before = self._rooms[room].gap
        self._rooms[room] = replace(self._rooms[room], gap=gap)
        return before

    def rooms(self):
        """All rooms, in the order of every list of rooms: by seats, the most first, then by name."""
        return sorted(self._rooms.values(), key=lambda r: (-r.seats, r.name))

    def usage(self, week):
        """Every room, in the order of `rooms`, with the minutes of a week that it is booked, as (name, minutes).
        A booking of a joined room also counts for each of its parts."""
        minutes = {room.name: 0 for room in self.rooms()}
        for booking in self._bookings.values():
            if booking.week == week:
                for name in {booking.room} | self._rooms[booking.room].parts:
                    minutes[name] += booking.minutes
        return list(minutes.items())

    def bookings_in(self, room):
        """The bookings of a room, sorted by start."""
        self._check_room(room)
        found = (b for b in self._bookings.values() if b.room == room)
        return sorted(found, key=lambda b: b.start)

    def bookings_on(self, day):
        """The bookings of a day in all rooms, sorted by start, those with the same start in the order of `rooms`."""
        place = {room.name: index for index, room in enumerate(self.rooms())}
        found = (b for b in self._bookings.values() if b.day == day)
        return sorted(found, key=lambda b: (b.start, place[b.room]))

    def _names_in_the_way(self, room):
        """The names of all rooms that are in the way of a room, its own among them."""
        own = self._rooms[room]
        return {other.name for other in self._rooms.values() if own.in_the_way_of(other)}

    def _bookings_in_the_way(self, room):
        names = self._names_in_the_way(room)
        return [b for b in self._bookings.values() if b.room in names]

    def _check_room(self, room):
        if room not in self._rooms:
            raise Refused("unknown_room")

    def _booking(self, number):
        if type(number) is not int or number not in self._bookings:
            raise Refused("unknown_booking")
        return self._bookings[number]

    def _booking_to_change(self, number):
        booking = self._booking(number)
        self._check_past(booking)
        return booking

    def _taken_spans(self, room, moving=None):
        """The spans that no booking of the room may overlap, in no particular order. They may overlap each other.
        Both booking and `free` go by these and by `_blocked_spans`, so a rule that blocks time belongs in one of them."""
        others = (b for b in self._bookings_in_the_way(room) if b.number != moving)
        return self._with_gaps(room, others)

    def _blocked_spans(self, room):
        """The spans of the blocks of all rooms in the way of a room."""
        names = self._names_in_the_way(room)
        return self._with_gaps(room, (b for b in self._blocks.values() if b.room in names))

    def _with_gaps(self, room, held):
        """The spans of bookings or blocks, each widened on both sides by the gap that the room must keep from it:
        the larger one of its own and that of the room of the booking or block."""
        own = self._rooms[room].gap
        gapped = ((h, max(own, self._rooms[h.room].gap)) for h in held)
        return [(h.start - gap, h.end + gap) for h, gap in gapped]

    def free(self, room, day):
        """The longest stretches of a day, as (start, end), earliest first, in which any booking of the room is accepted."""
        self._check_room(room)
        opening, closing = self._hours.on(day)
        start = max(opening, self._now)
        stretches = []
        for taken_from, taken_to in sorted(self._taken_spans(room) + self._blocked_spans(room)):
            stretches.append((start, min(taken_from, closing)))
            start = max(start, taken_to)
        stretches.append((start, closing))
        return [(s, e) for s, e in stretches if s < e]

    def find(self, people, minutes, day):
        """The earliest time of a day at which a room with seats for `people` can be booked for `minutes`, as
        (room name, start). Of several rooms at that time it is the first in the order of `rooms`."""
        found = [(start, room.name)
                 for room in self.rooms() if room.seats_enough(people)
                 for start, end in self.free(room.name, day) if end - start >= minutes]
        if not found:
            raise Refused("nothing_free")
        start, name = min(found, key=lambda place: place[0])
        return name, start

    def _check_places(self, *bookings):
        """The rules for giving bookings a place and time, new or moved. `bookings` are as they would be afterwards;
        what one holds in the store, under its number, is not in its own way. Each rule is checked for all of them
        before the next one, so that the error that comes first in the order is named."""
        rules = (self._check_past, self._check_seats, self._check_hours, self._check_blocks, self._check_quota, self._check_taken)
        for check in rules:
            for booking in bookings:
                check(booking)

    def _check_seats(self, booking):
        if not self._rooms[booking.room].seats_enough(booking.people):
            raise Refused("too_small")

    def _check_blocks(self, booking):
        if overlaps_any(booking.start, booking.end, self._blocked_spans(booking.room)):
            raise Refused("blocked")

    def _check_taken(self, booking):
        if overlaps_any(booking.start, booking.end, self._taken_spans(booking.room, moving=booking.number)):
            raise Refused("taken")

    def book(self, room, start, end, person, people, series=None):
        """Book a room and return the number of the booking."""
        self._check_room(room)
        booking = Booking(self._next_number, room, start, end, person, people, series)
        self._check_places(booking)
        self._next_number += 1
        self._put("booked", booking)
        return booking.number

    def book_series(self, room, spans, person, people):
        """Book a room for every (start, end) of `spans`, in their order, or for none of them.
        Return the number of the series and the numbers of the bookings."""
        series = self._next_series
        with self._all_or_nothing():
            numbers = [self.book(room, start, end, person, people, series) for start, end in spans]
        self._next_series += 1
        return series, numbers

    @contextmanager
    def _all_or_nothing(self):
        """Take back all bookings, booking numbers and messages of the block when a part of it is refused."""
        before = dict(self._bookings), list(self._unsent), self._next_number
        try:
            yield
        except Refused:
            self._bookings, self._unsent, self._next_number = before
            raise

    def move(self, number, room, start, end):
        """Give a booking a new place and time."""
        self._check_room(room)
        moved = replace(self._booking_to_change(number), room=room, start=start, end=end)
        self._check_places(moved)
        self._put("moved", moved)

    def swap(self, first, second):
        """Let two different bookings exchange their rooms and times."""
        one, other = self._booking(first), self._booking(second)
        swapped = [replace(a, room=b.room, start=b.start, end=b.end) for a, b in ((one, other), (other, one))]
        with self._all_or_nothing():
            for booking in swapped:
                self._put("moved", booking)
            # Checked only now: both old places are gone, and each booking sees the new place of the other.
            # A booking that has started is refused here too, as the other one would get its start.
            self._check_places(*swapped)

    def block(self, room, start, end):
        """Close a room from `start` to `end`, cancel the bookings that this hits, unless they have started, and return
        the number of the block."""
        self._check_room(room)
        block = Block(self._next_block, room, start, end)
        self._check_past(block)
        self._blocks[block.number] = block
        self._next_block += 1
        for booking in self._bookings_in_the_way(room):
            if not self._has_started(booking) and overlaps_any(booking.start, booking.end, [(start, end)]):
                self._end(booking)
        return block.number

    def unblock(self, number):
        if type(number) is not int or number not in self._blocks:
            raise Refused("unknown_block")
        del self._blocks[number]

    def blocks_in(self, room):
        """The blocks of a room that have not ended, the highest number first."""
        self._check_room(room)
        return [b for b in reversed(self._blocks.values()) if b.room == room]

    def wait(self, room, start, end, person, people):
        """Keep a waiting request for a booking and return its number."""
        number = self._next_waiting
        self._waiting[number] = Request(number, room, start, end, person, people)
        self._next_waiting += 1
        return number

    def waiting_in(self, room):
        """The waiting requests of a room, the highest number first."""
        self._check_room(room)
        return [r for r in reversed(self._waiting.values()) if r.room == room]

    def cancel_waiting(self, number):
        if type(number) is not int or number not in self._waiting:
            raise Refused("unknown_waiting")
        del self._waiting[number]

    def try_waiting(self):
        """Try every waiting request once, in the order of the numbers: book those that all rules now allow."""
        for request in list(self._waiting.values()):
            try:
                self.book(request.room, request.start, request.end, request.person, request.people)
            except Refused:
                continue
            del self._waiting[request.number]

    def minutes_of_persons(self, numbers):
        """The minutes booked altogether by the persons of the bookings with these numbers, each person once."""
        persons = [self._booking(n).person for n in numbers]
        return sum(b.minutes for b in self._bookings.values() if b.person in persons)

    def cancel(self, number):
        self._end(self._booking_to_change(number))

    def cancel_series(self, series):
        """Cancel the bookings of a series that still exist and have not started, and return how many there were."""
        found = [b for b in self._bookings.values() if b.series == series and not self._has_started(b)]
        if type(series) is not int or not found:
            raise Refused("unknown_series")
        for booking in found:
            self._end(booking)
        return len(found)

    def _put(self, kind, booking):
        """Every new, moved or copied booking is written here, so that its person is told. One that gets a new
        place or time must be confirmed again."""
        old = self._bookings.get(booking.number)
        if old is not None and old.place != booking.place:
            booking = replace(booking, confirmed=False)
        self._bookings[booking.number] = booking
        self._unsent.append(Message(kind, booking))

    def _end(self, booking):
        """Every booking that ends is removed here, so that its person is told."""
        del self._bookings[booking.number]
        self._unsent.append(Message("cancelled", booking))

    def send_messages(self):
        """Send the messages of the command just carried out, in the order of the booking numbers."""
        self._messages += sorted(self._unsent, key=lambda m: m.booking.number)
        self._unsent.clear()

    def messages_to(self, person):
        """The messages sent to a person, oldest first."""
        return [m for m in self._messages if m.booking.person == person]
