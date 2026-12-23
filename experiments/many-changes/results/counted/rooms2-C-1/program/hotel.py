"""The rooms and their bookings, kept in memory."""

from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace

from refusal import Refused, first_of
from values import require

MINUTES_PER_DAY = 1440
MINUTES_PER_WEEK = 7 * MINUTES_PER_DAY


@dataclass(frozen=True)
class Hours:
    """The opening hours of every day, in minutes from the beginning of the day."""
    open: int = 0
    close: int = MINUTES_PER_DAY

    def on(self, day):
        """The minutes of opening and closing on that day."""
        midnight = day * MINUTES_PER_DAY
        return midnight + self.open, midnight + self.close

    def cover(self, start, end):
        """Whether the time lies within the hours of the day it starts in, and so within that day."""
        opening, closing = self.on(start // MINUTES_PER_DAY)
        return opening <= start and end <= closing


@dataclass(frozen=True)
class Booking:
    room: str
    start: int
    end: int
    person: str
    people: int
    series: int = None  # the number of the series it was booked in, if any
    confirmed: bool = False  # whether it has been confirmed for the room and time it has

    @property
    def place(self):
        """The room and time."""
        return self.room, self.start, self.end

    @property
    def minutes(self):
        return self.end - self.start

    @property
    def week(self):
        return self.start // MINUTES_PER_WEEK

    def at_place_of(self, other):
        """This booking with the room and time of the other."""
        return replace(self, room=other.room, start=other.start, end=other.end)


@dataclass(frozen=True)
class Block:
    """A time for which a room is closed."""
    room: str
    start: int
    end: int


def overlaps(start, end, times):
    """Whether the time from `start` up to `end` shares a minute with one of the (since, until) pairs."""
    return any(start < until and since < end for since, until in times)


def require_number(number, kept, error):
    """Refuse with `error` what is not the number of one of the `kept` things."""
    if type(number) is not int or number not in kept:
        raise Refused(error)


def renamed(kept, person, name):
    """The numbered bookings `kept`, with those of `person` now under `name`."""
    return {number: replace(b, person=name) if b.person == person else b for number, b in kept.items()}


class Hotel:
    def __init__(self):
        self.rooms = {}  # name -> seats
        self.gaps = {}  # name -> minutes to be left between two bookings
        self.parts = {}  # name of each joined room -> the names of the rooms it consists of
        self.bookings = {}
        self.quotas = []  # (person, minutes a week) of each limited person; a person may be any JSON value
        self.last_number = 0  # of the bookings
        self.last_series = 0
        self.waiting = {}  # number -> the booking asked for by each waiting request, in the order of the numbers
        self.last_waiting = 0
        self.blocks = {}  # number -> the Block, of those that have not ended
        self.last_block = 0
        self.hours = Hours()
        self.now = 0  # the present time, in minutes
        self.confirm_minutes = None  # how long before its start a booking must be confirmed; None for no need
        self.changes = {}  # number -> (kind, booking) of each booking the running command changed
        self.messages = []  # (person, message), oldest first

    def set_hours(self, hours):
        """Change the opening hours and give those valid until now. Bookings that exist stay."""
        before, self.hours = self.hours, hours
        return before

    def set_now(self, time):
        """Move the present time forward, end the waiting requests that would start before it, and cancel the bookings
        that were not confirmed in time."""
        require(time >= self.now)
        self.now = time
        self.waiting = {number: b for number, b in self.waiting.items() if not self.started(b)}
        self.cancel_unconfirmed()

    def set_confirm(self, minutes):
        """Change how long before its start a booking must be confirmed and give what was valid until now."""
        before, self.confirm_minutes = self.confirm_minutes, minutes
        return before

    def confirm(self, number):
        """Confirm the booking of that number. This is no change its person is told of."""
        booking = self.require_booking(number)
        self.require_not_past(booking.start)
        self.bookings[number] = replace(booking, confirmed=True)

    def cancel_unconfirmed(self):
        """Cancel the unconfirmed bookings that have not started but start too soon from now."""
        if self.confirm_minutes is None:
            return
        deadline = self.now + self.confirm_minutes
        for number, booking in list(self.bookings.items()):
            if not booking.confirmed and not self.started(booking) and booking.start < deadline:
                self.cancel(number)

    def started(self, booking):
        """Whether the booking started before now, so that no command can cancel or move it any more."""
        return booking.start < self.now

    def require_not_past(self, start):
        """Refuse a time that starts before now."""
        if start < self.now:
            raise Refused("past")

    def require_room(self, room):
        if room not in self.rooms:
            raise Refused("unknown_room")

    def add_room(self, room, seats):
        if room in self.rooms:
            raise Refused("exists")
        self.rooms[room] = seats
        self.gaps[room] = 0

    def join(self, room, parts):
        """Add a room that consists of the rooms `parts`, none of which may be a joined one."""
        require(not any(part in self.parts for part in parts))
        for part in parts:
            self.require_room(part)
        self.add_room(room, sum(self.rooms[part] for part in parts))
        self.parts[room] = frozenset(parts)

    def used_by(self, room):
        """The names of the rooms that whoever uses this room uses: its parts, or else only itself."""
        return self.parts.get(room, {room})

    def in_the_way(self, room, other):
        """Whether the two rooms cannot be used at the same time."""
        return not self.used_by(room).isdisjoint(self.used_by(other))

    def remove_room(self, room):
        """Remove the room and every joined room it is a part of."""
        self.require_room(room)
        for joined in [name for name, parts in self.parts.items() if room in parts]:
            self.drop_room(joined)
        self.drop_room(room)

    def drop_room(self, room):
        """Cancel the bookings of a room, end its waiting requests and blocks, and forget the room."""
        for number, booking in self.bookings_in(room):
            if self.started(booking):
                del self.bookings[number]  # without a message
            else:
                self.cancel(number)
        self.waiting = {number: b for number, b in self.waiting.items() if b.room != room}
        self.blocks = {number: b for number, b in self.blocks.items() if b.room != room}
        del self.rooms[room], self.gaps[room]
        self.parts.pop(room, None)

    def set_gap(self, room, minutes):
        """Change the gap of a room and give the one valid until now. Bookings that exist stay."""
        self.require_room(room)
        before, self.gaps[room] = self.gaps[room], minutes
        return before

    def quota_of(self, person):
        """The minutes a week that person may have booked; None for no limit."""
        return next((minutes for limited, minutes in self.quotas if limited == person), None)

    def set_quota(self, person, minutes):
        """Change the quota of a person and give the one valid until now. Bookings that exist stay."""
        before = self.quota_of(person)
        others = [pair for pair in self.quotas if pair[0] != person]
        self.quotas = others if minutes is None else [*others, (person, minutes)]
        return before

    def rename_person(self, person, name):
        """Hand everything kept for `person` over to `name`, who may have things already. This sends no message."""
        if person == name:
            return
        self.bookings = renamed(self.bookings, person, name)
        self.waiting = renamed(self.waiting, person, name)
        self.messages = [(name if receiver == person else receiver, message) for receiver, message in self.messages]
        self.hand_over_quota(person, name)

    def hand_over_quota(self, person, name):
        """End the quota of `person`; `name` gets it only when it has none of its own."""
        quota = self.set_quota(person, None)
        if self.quota_of(name) is None:
            self.set_quota(name, quota)

    def rooms_by_size(self):
        """The (name, seats) pairs of all rooms in the order of every list of rooms: most seats first, then by name."""
        return sorted(self.rooms.items(), key=lambda pair: (-pair[1], pair[0]))

    def usage(self, week):
        """The (name, minutes booked in that week) of every room, in the order of lists of rooms. A booking counts for its
        room and, when that is a joined one, for its parts. A `week` of None is the present week."""
        asked = self.now // MINUTES_PER_WEEK if week is None else week
        minutes = dict.fromkeys(self.rooms, 0)
        for booking in self.bookings.values():
            if booking.week == asked:
                for room in {booking.room} | self.used_by(booking.room):
                    minutes[room] += booking.minutes
        return [(name, minutes[name]) for name, _ in self.rooms_by_size()]

    def book(self, booking):
        """Keep the booking and give its number."""
        self.require_place(booking)
        self.last_number += 1
        self.put(self.last_number, booking, "booked")
        return self.last_number

    def wait_for(self, booking):
        """Keep the booking as a waiting request and give the number of the request."""
        self.last_waiting += 1
        self.waiting[self.last_waiting] = booking
        return self.last_waiting

    def cancel_waiting(self, number):
        """End the waiting request of that number."""
        require_number(number, self.waiting, "unknown_waiting")
        del self.waiting[number]

    def waiting_in(self, room):
        """The (number, booking) pairs of the waiting requests for a room, highest number first."""
        self.require_room(room)
        return [(number, b) for number, b in reversed(self.waiting.items()) if b.room == room]

    def book_waiting(self):
        """Try every waiting request once, in the order of the numbers, and end those that can be booked."""
        for number, booking in list(self.waiting.items()):
            with suppress(Refused):
                self.book(booking)
                del self.waiting[number]

    def block(self, room, start, end):
        """Close the room for that time, cancel the bookings in its way that overlap it and have not started, and
        give the number of the block."""
        self.require_room(room)
        self.require_not_past(start)
        self.last_block += 1
        self.blocks[self.last_block] = Block(room, start, end)
        for number, b in self.bookings_in_the_way(room):
            if not self.started(b) and overlaps(b.start, b.end, [(start, end)]):
                self.cancel(number)
        return self.last_block

    def unblock(self, number):
        """End the block of that number."""
        require_number(number, self.blocks, "unknown_block")
        del self.blocks[number]

    def blocks_in(self, room):
        """The (number, block) pairs of a room, highest number first."""
        self.require_room(room)
        return [(number, b) for number, b in reversed(self.blocks.items()) if b.room == room]

    def blocked_times(self, room):
        """The (since, until) pairs of minutes that the blocks of a room and of the rooms in its way, with their gaps,
        leave to no booking of it, earliest first."""
        return self.with_gaps(room, [b for b in self.blocks.values() if self.in_the_way(room, b.room)])

    def book_series(self, first, every, times):
        """Book `first` and its repetitions, `every` days apart, `times` in all, or none of them. Give the number of
        the series and the numbers of its bookings in the order of time."""
        series = self.last_series + 1
        step = every * MINUTES_PER_DAY
        with self.all_or_nothing():
            numbers = [self.book(replace(first, start=first.start + shift, end=first.end + shift, series=series))
                       for shift in range(0, times * step, step)]
        self.last_series = series
        return series, numbers

    @contextmanager
    def all_or_nothing(self):
        """When something inside is refused, leave bookings, their numbers and the messages to send as before."""
        before = dict(self.bookings), dict(self.changes), self.last_number
        try:
            yield
        except Refused:
            self.bookings, self.changes, self.last_number = before
            raise

    def move(self, number, room, start, end):
        """Put the booking of that number to a new room and time and give it as it then is."""
        self.require_room(room)
        booking = self.require_booking(number)
        self.require_not_past(booking.start)
        moved = replace(booking, room=room, start=start, end=end)
        self.require_place(moved, number)
        self.put(number, moved, "moved")
        return moved

    def swap(self, first, second):
        """Let the bookings of two numbers exchange their rooms and times and give both as they then are."""
        one, other = self.require_booking(first), self.require_booking(second)
        self.require_not_past(min(one.start, other.start))
        swapped = {first: one.at_place_of(other), second: other.at_place_of(one)}
        with self.all_or_nothing():
            for number, booking in swapped.items():
                self.put(number, booking, "moved")
            self.require_places(swapped)
        return list(swapped.values())

    def require_places(self, numbers):
        """Refuse when one of the kept bookings of these numbers may not be where it is, given all the others."""
        refusals = []
        for number in numbers:
            try:
                self.require_place(self.bookings[number], number)
            except Refused as refused:
                refusals.append(refused)
        if refusals:
            raise first_of(refusals)

    def put(self, number, booking, kind):
        """Keep the booking under that number. Every new or moved booking is kept through this. One that gets another room
        or time than it had must be confirmed again."""
        old = self.bookings.get(number)
        if old is not None and old.place != booking.place:
            booking = replace(booking, confirmed=False)
        self.bookings[number] = booking
        self.changes[number] = (kind, booking)

    def require_place(self, booking, number=None):
        """Refuse a booking that may not be put to its room and time. `number` is the one it already has, whose
        old time is no obstacle."""
        self.require_room(booking.room)
        self.require_not_past(booking.start)
        if booking.people > self.rooms[booking.room]:
            raise Refused("too_small")
        if not self.hours.cover(booking.start, booking.end):
            raise Refused("outside_hours")
        if overlaps(booking.start, booking.end, self.blocked_times(booking.room)):
            raise Refused("blocked")
        self.require_quota(booking, number)
        if overlaps(booking.start, booking.end, self.taken_times(booking.room, number)):
            raise Refused("taken")

    def require_quota(self, booking, number=None):
        """Refuse a booking with which its person would exceed their quota in its week. `number` is as in
        `require_place`."""
        quota = self.quota_of(booking.person)
        if quota is None:
            return
        others = [b for taken_by, b in self.bookings.items() if taken_by != number]
        booked = sum(b.minutes for b in others if b.person == booking.person and b.week == booking.week)
        if booked + booking.minutes > quota:
            raise Refused("over_quota")

    def taken_times(self, room, number=None):
        """The (since, until) pairs of minutes that the bookings in the way of a room, with their gaps, leave to no
        other booking of it, earliest first. The booking of `number` is left out."""
        others = [b for taken_by, b in self.bookings_in_the_way(room) if taken_by != number]
        return self.with_gaps(room, others)

    def with_gaps(self, room, kept):
        """The (since, until) pairs of the `kept` bookings or blocks, each widened on both sides by the larger gap of
        its room and `room`, earliest first."""
        widened = [(k, max(self.gaps[room], self.gaps[k.room])) for k in kept]
        return sorted((k.start - gap, k.end + gap) for k, gap in widened)

    def day_or_present(self, day):
        """The day asked about; a `day` of None is the present day."""
        return self.now // MINUTES_PER_DAY if day is None else day

    def free_times(self, room, day):
        """The longest (start, end) stretches of that day in which any booking of the room is accepted, earliest first.
        A `day` of None is the present day."""
        self.require_room(room)
        opening, closing = self.hours.on(self.day_or_present(day))
        start = max(opening, self.now)
        free = []
        closed = sorted(self.taken_times(room) + self.blocked_times(room))
        for since, until in [*closed, (closing, closing)]:
            end = min(since, closing)
            if start < end:
                free.append((start, end))
            start = max(start, until)
        return free

    def find(self, people, minutes, day):
        """The (room, start) of the earliest time of that day at which a room with seats for `people` can be booked for
        `minutes`; of several rooms, the first in the order of lists of rooms."""
        found = [(room, start) for room, seats in self.rooms_by_size() if seats >= people
                 for start, end in self.free_times(room, day) if end - start >= minutes]
        if not found:
            raise Refused("nothing_free")
        return min(found, key=lambda room_and_start: room_and_start[1])

    def require_booking(self, number):
        """The booking of that number; refused when there is none."""
        require_number(number, self.bookings, "unknown_booking")
        return self.bookings[number]

    def cancel(self, number):
        """End the booking of that number. Every booking that ends is ended through this."""
        self.changes[number] = ("cancelled", self.require_booking(number))
        del self.bookings[number]

    def cancel_booking(self, number):
        """End the booking of that number on request, which one that has started refuses."""
        self.require_not_past(self.require_booking(number).start)
        self.cancel(number)

    def cancel_series(self, series):
        """End all bookings of that series that have not started and give how many there were."""
        numbers = [number for number, b in self.bookings.items()
                   if b.series is not None and b.series == series and not self.started(b)]
        if not numbers:
            raise Refused("unknown_series")
        for number in numbers:
            self.cancel(number)
        return len(numbers)

    def send_messages(self):
        """Tell the persons of all bookings changed since the last call, in the order of the booking numbers."""
        for number, (kind, b) in sorted(self.changes.items()):
            message = {"kind": kind, "booking": number, "room": b.room, "start": b.start, "end": b.end}
            self.messages.append((b.person, message))
        self.changes.clear()

    def messages_to(self, person):
        """The messages sent to that person, oldest first."""
        return [message for receiver, message in self.messages if receiver == person]

    def minutes_booked(self, placed):
        """The minutes that the persons of the `placed` bookings have booked altogether, each person counted once."""
        persons = [b.person for b in placed]
        return sum(b.minutes for b in self.bookings.values() if b.person in persons)

    def bookings_in_the_way(self, room):
        """The (number, booking) pairs of all rooms in the way of this one, itself included."""
        return [(number, b) for number, b in self.bookings.items() if self.in_the_way(room, b.room)]

    def plan(self, day):
        """The (number, booking) pairs of all rooms on that day, sorted by start, those with the same start in the order
        of lists of rooms. A `day` of None is the present day."""
        asked = self.day_or_present(day)
        place = {name: index for index, (name, _) in enumerate(self.rooms_by_size())}
        found = [(number, b) for number, b in self.bookings.items() if b.start // MINUTES_PER_DAY == asked]
        return sorted(found, key=lambda pair: (pair[1].start, place[pair[1].room]))

    def bookings_in(self, room):
        """The (number, booking) pairs of a room, sorted by start."""
        self.require_room(room)
        found = [(number, b) for number, b in self.bookings.items() if b.room == room]
        return sorted(found, key=lambda pair: pair[1].start)
