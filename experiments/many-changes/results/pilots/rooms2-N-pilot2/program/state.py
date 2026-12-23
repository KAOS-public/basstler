"""The rooms, bookings and blocks, kept in memory."""
from dataclasses import dataclass, replace
from typing import Optional

from errors import Refused, first_in_order
from values import MINUTES_PER_DAY, MINUTES_PER_WEEK, require


@dataclass(frozen=True)
class Room:
    name: str
    seats: int
    gap: int = 0  # minutes to stay free between two bookings, for cleaning
    parts: frozenset = frozenset()  # names of the rooms a joined room consists of

    @property
    def footprint(self):
        """The names of the rooms that whoever uses this room uses."""
        return self.parts or {self.name}

    def counts_for(self, name):
        """Whether a booking of this room counts as use of the room `name`."""
        return name == self.name or name in self.parts

    def in_the_way_of(self, other):
        return not self.footprint.isdisjoint(other.footprint)


@dataclass(frozen=True)
class Claim:
    """What a booking and a waiting request both hold."""
    number: int  # bookings and waiting requests are each numbered on their own
    room: str
    start: int
    end: int
    person: str
    people: int


@dataclass(frozen=True)
class Booking(Claim):
    series: Optional[int] = None  # the number of its series, if it is in one
    confirmed: bool = False  # holds only for the present room and time

    @property
    def place_and_time(self):
        return self.room, self.start, self.end

    @property
    def minutes(self):
        return self.end - self.start


@dataclass(frozen=True)
class Request(Claim):
    """A waiting request: a booking to be made as soon as the rules allow it."""


@dataclass(frozen=True)
class Block:
    """A time in which a room is closed, for repairs."""
    number: int
    room: str
    start: int
    end: int

    @property
    def span(self):
        return self.start, self.end


@dataclass(frozen=True)
class Message:
    """What a person is told about one of their bookings."""
    kind: str  # booked, moved or cancelled
    booking: Booking  # as it is afterwards; if cancelled, as it was last


@dataclass(frozen=True)
class Hours:
    """The opening hours of every day, in minutes from its beginning."""
    opens: int = 0
    closes: int = MINUTES_PER_DAY

    def span_on(self, day):
        """Opening and closing time of that day, counted from day 0."""
        day_begin = day * MINUTES_PER_DAY
        return day_begin + self.opens, day_begin + self.closes

    def contain(self, start, end):
        """Whether the time lies within one day and within its opening hours."""
        opens, closes = self.span_on(day_containing(start))
        return opens <= start and end <= closes


def day_containing(minute):
    """The number of the day that minute lies in, counted from day 0."""
    return minute // MINUTES_PER_DAY


def week_containing(minute):
    """The number of the week that minute lies in; week 0 is day 0 to 6."""
    return minute // MINUTES_PER_WEEK


def minutes_in_week(bookings, week):
    """The minutes of those of the bookings that lie in that week.

    A booking lies within one day, so its start tells its week.
    """
    return sum(b.minutes for b in bookings if week_containing(b.start) == week)


def overlap(start, end, span):
    """Whether the time from `start` to `end` shares a minute with the span."""
    return span[0] < end and start < span[1]


def overlaps_any(start, end, spans):
    return any(overlap(start, end, span) for span in spans)


def put_in_place_of(booking, other):
    """The booking as it is with the room and time of the other one."""
    return replace(booking, room=other.room, start=other.start, end=other.end)


def renamed(claim, person, name):
    """The booking or waiting request, under `name` if it is of that person."""
    return replace(claim, person=name) if claim.person == person else claim


def renamed_entries(entries, person, name):
    """Bookings or waiting requests by number, after a person got a new name."""
    return {number: renamed(claim, person, name)
            for number, claim in entries.items()}


def require_entry(entries, number, code):
    """The entry of that number; refuses with `code` if there is none."""
    if not isinstance(number, int) or number not in entries:
        raise Refused(code)
    return entries[number]


def uncovered(span, taken):
    """The longest stretches of the span that no taken span covers, in order."""
    start, end = span
    stretches = []
    for taken_start, taken_end in sorted(taken):
        stretches.append((start, min(taken_start, end)))
        start = max(start, taken_end)
    stretches.append((start, end))
    return [(first, last) for first, last in stretches if first < last]


class State:
    def __init__(self):
        self._rooms = {}
        self._bookings = {}
        self._last_number = 0
        self._last_series = 0
        self._waiting = {}  # requests by number, in the order of the numbers
        self._last_waiting = 0
        self._blocks = {}  # blocks by number, in the order of the numbers
        self._last_block = 0
        self._now = 0  # the present time
        self._hours = Hours()
        self._quotas = {}  # minutes per week by person; None or absent: no limit
        self._confirm_minutes = None  # how early to confirm; None: no need
        self._unsent = []  # messages of the command now running
        self._sent = []  # oldest first

    def add_room(self, name, seats):
        self._enter_room(Room(name, seats))

    def join(self, name, parts):
        """Adds a room that consists of the rooms named in `parts`.

        A part may not be a joined room itself.
        """
        require(not any(part in self._rooms and self._rooms[part].parts
                        for part in parts))
        seats = sum(self.require_room(part).seats for part in parts)
        self._enter_room(Room(name, seats, parts=parts))

    def _enter_room(self, room):
        if room.name in self._rooms:
            raise Refused("exists")
        self._rooms[room.name] = room

    def require_room(self, name):
        """The room of that name; refuses with unknown_room if there is none."""
        if name not in self._rooms:
            raise Refused("unknown_room")
        return self._rooms[name]

    def rooms(self):
        """All rooms, in no promised order."""
        return list(self._rooms.values())

    def remove_room(self, name):
        """Removes a room and every joined room it is a part of."""
        self.require_room(name)
        joined = [r.name for r in self._rooms.values() if name in r.parts]
        for gone in [name, *joined]:
            self._remove_with_belongings(gone)

    def _remove_with_belongings(self, name):
        """Removes one room with all that belongs to it.

        Its bookings are cancelled, its waiting requests and blocks end.
        """
        for booking in self.bookings_in(name):
            self._end_booking(booking)
        for request in self.waiting_for(name):
            del self._waiting[request.number]
        for block in self.blocks_of(name):
            del self._blocks[block.number]
        del self._rooms[name]

    @property
    def now(self):
        """The present time."""
        return self._now

    def advance_to(self, time):
        """Sets the present time, which may not be earlier than it was.

        Waiting requests that would start before it end, without a message.
        Bookings that should be confirmed by now and are not get cancelled.
        """
        self._now = time
        self._end_past_requests()
        self._cancel_unconfirmed()

    def _end_past_requests(self):
        for request in list(self._waiting.values()):
            if self._is_past(request.start):
                del self._waiting[request.number]

    def _cancel_unconfirmed(self):
        if self._confirm_minutes is None:
            return
        due_before = self._now + self._confirm_minutes
        self._cancel_upcoming(
            lambda b: not b.confirmed and b.start < due_before)

    def _cancel_upcoming(self, is_hit):
        """Cancels the bookings `is_hit` picks of those not started before now."""
        for booking in list(self._bookings.values()):
            if not self._is_past(booking.start) and is_hit(booking):
                self._end_booking(booking)

    def _is_past(self, start):
        """Whether a time starting then starts before the present time."""
        return start < self._now

    def _require_not_past(self, start):
        """Refuses with past a new time, or a change to a booking, that early.

        Every command that puts something to a time, or changes a booking,
        must get this check, directly or through `require_bookable`.
        """
        if self._is_past(start):
            raise Refused("past")

    def set_hours(self, opens, closes):
        """Sets the opening hours and returns those valid until now."""
        before, self._hours = self._hours, Hours(opens, closes)
        return before

    def set_gap(self, name, minutes):
        """Sets the gap of a room and returns the one valid until now."""
        room = self.require_room(name)
        self._rooms[name] = replace(room, gap=minutes)
        return room.gap

    def set_quota(self, person, minutes):
        """Sets the weekly quota of a person and returns the one until now."""
        before = self._quotas.get(person)
        self._quotas[person] = minutes
        return before

    def rename_person(self, person, name):
        """Gives a person a new name everywhere, without a message.

        A name that is in use already makes one person of the two. Whatever is
        kept for a person must be renamed here.
        """
        self._bookings = renamed_entries(self._bookings, person, name)
        self._waiting = renamed_entries(self._waiting, person, name)
        self._sent = [replace(m, booking=renamed(m.booking, person, name))
                      for m in self._sent]
        self._rename_quota(person, name)

    def _rename_quota(self, person, name):
        """The quota of `name` stays; only if it has none, the old one counts."""
        old = self._quotas.pop(person, None)
        if self._quotas.get(name) is None:
            self._quotas[name] = old

    def set_confirm(self, minutes):
        """Sets how early to confirm and returns what was valid until now."""
        before, self._confirm_minutes = self._confirm_minutes, minutes
        return before

    def confirm(self, number):
        booking = self.require_booking(number)
        self._require_not_past(booking.start)
        self._bookings[number] = replace(booking, confirmed=True)

    def require_bookable(self, room, start, end, person, people, moving=(),
                         planned=()):
        """Refuses a booking that may not be put there.

        Every command that puts a booking to a time or room must call this.
        `moving` are the numbers of bookings about to leave their present places,
        which therefore are no obstacles. `planned` are bookings about to be
        made or put to a new place, which are obstacles there already and count
        towards the quota.
        A new rule about when a booking is possible must hold in `free_times`
        too: put it into `Hours.span_on`, `_taken_spans` or `_blocked_spans`,
        which both use, or extend both.
        """
        wanted = self.require_room(room)
        self._require_not_past(start)
        if people > wanted.seats:
            raise Refused("too_small")
        if not self._hours.contain(start, end):
            raise Refused("outside_hours")
        if overlaps_any(start, end, self._blocked_spans(wanted)):
            raise Refused("blocked")
        self._require_within_quota(person, start, end, moving, planned)
        if overlaps_any(start, end,
                        self._taken_spans(wanted, moving, planned)):
            raise Refused("taken")

    def _require_within_quota(self, person, start, end, moving, planned):
        """Refuses if the person would exceed their quota in that week."""
        quota = self._quotas.get(person)
        if quota is None:
            return
        others = minutes_in_week(
            (b for b in self._staying_and_planned(moving, planned)
             if b.person == person),
            week_containing(start))
        if others + end - start > quota:
            raise Refused("over_quota")

    def _staying_and_planned(self, moving, planned):
        """The bookings that stay where they are, and those about to be placed."""
        staying = [b for b in self._bookings.values() if b.number not in moving]
        return staying + list(planned)

    def _rooms_in_the_way_of(self, name):
        """The names of the rooms in the way of that room, its own included."""
        room = self._rooms[name]
        return {other.name for other in self._rooms.values()
                if other.in_the_way_of(room)}

    def _taken_spans(self, room, moving=(), planned=()):
        """The times of a room that bookings keep others from, in no order."""
        return self._spans_with_gaps(
            room, self._staying_and_planned(moving, planned))

    def _blocked_spans(self, room):
        """The times of a room that blocks keep bookings from, in no order."""
        return self._spans_with_gaps(room, self._blocks.values())

    def _spans_with_gaps(self, room, occupants):
        """What no new booking of the room may overlap because of these.

        `occupants` are bookings or blocks. Around each one that is in the way
        of the room, the larger gap of the two rooms is kept.
        """
        in_the_way = self._rooms_in_the_way_of(room.name)
        spans = []
        for occupant in occupants:
            if occupant.room in in_the_way:
                gap = max(room.gap, self._rooms[occupant.room].gap)
                spans.append((occupant.start - gap, occupant.end + gap))
        return spans

    def free_times(self, room, day):
        """The longest stretches of that day in which any booking is accepted."""
        wanted = self.require_room(room)
        closed = self._taken_spans(wanted) + self._blocked_spans(wanted)
        opens, closes = self._hours.span_on(day)
        return uncovered((max(opens, self._now), closes), closed)

    def free_starts(self, room, day, minutes):
        """The start of each free stretch of that day that is long enough."""
        return [start for start, end in self.free_times(room, day)
                if end - start >= minutes]

    def book(self, room, start, end, person, people):
        self.require_bookable(room, start, end, person, people)
        booking = Booking(self._last_number + 1, room, start, end, person, people)
        self._add_booking(booking)
        return booking

    def add_waiting(self, room, start, end, person, people):
        """Takes a waiting request and returns its number."""
        self._last_waiting += 1
        self._waiting[self._last_waiting] = Request(
            self._last_waiting, room, start, end, person, people)
        return self._last_waiting

    def book_waiting(self):
        """Tries each waiting request once; those now bookable are booked."""
        for request in list(self._waiting.values()):
            try:
                self.book(request.room, request.start, request.end,
                          request.person, request.people)
            except Refused:
                continue
            del self._waiting[request.number]

    def cancel_waiting(self, number):
        """Ends a waiting request; refuses with unknown_waiting if none."""
        require_entry(self._waiting, number, "unknown_waiting")
        del self._waiting[number]

    def waiting_for(self, room):
        """The waiting requests for a room, in the order of their numbers."""
        return [r for r in self._waiting.values() if r.room == room]

    def block(self, room, start, end):
        """Closes a room for that time and returns the number of the block.

        Every booking that overlaps the time, in this room or in one in its way,
        is cancelled, unless it started before the present time.
        """
        self.require_room(room)
        self._require_not_past(start)
        self._last_block += 1
        block = Block(self._last_block, room, start, end)
        self._blocks[block.number] = block
        in_the_way = self._rooms_in_the_way_of(room)
        self._cancel_upcoming(
            lambda b: (b.room in in_the_way
                       and overlap(b.start, b.end, block.span)))
        return block.number

    def unblock(self, number):
        """Ends a block; refuses with unknown_block if none."""
        require_entry(self._blocks, number, "unknown_block")
        del self._blocks[number]

    def blocks_of(self, room):
        """The blocks of a room, in the order of their numbers."""
        return [b for b in self._blocks.values() if b.room == room]

    def book_series(self, room, start, end, person, people, every, times):
        """Books the time `times` times, `every` that many days apart.

        Returns the number of the series and its bookings in the order of time.
        If one of them is refused, none is made.
        """
        series = self._last_series + 1
        planned = []
        for index in range(times):
            shift = index * every * MINUTES_PER_DAY
            self.require_bookable(room, start + shift, end + shift, person,
                                  people, planned=planned)
            planned.append(Booking(self._last_number + 1 + index, room,
                                   start + shift, end + shift, person, people,
                                   series))
        for booking in planned:
            self._add_booking(booking)
        self._last_series = series
        return series, planned

    def move(self, number, room, start, end):
        """Gives a booking a new place and time and returns it as it is then."""
        self.require_room(room)
        booking = self.require_booking(number)
        self._require_not_past(booking.start)
        self.require_bookable(room, start, end, booking.person, booking.people,
                              moving={number})
        moved = replace(booking, room=room, start=start, end=end)
        self._put_booking("moved", moved)
        return moved

    def swap(self, first, second):
        """Lets two bookings exchange rooms and times; returns them as then."""
        one = self.require_booking(first)
        other = self.require_booking(second)
        self._require_not_past(min(one.start, other.start))
        swapped = [put_in_place_of(one, other), put_in_place_of(other, one)]
        self._require_all_bookable(swapped, moving={first, second})
        for booking in swapped:
            self._put_booking("moved", booking)
        return swapped

    def _require_all_bookable(self, placed, moving):
        """Refuses unless all these bookings may be put where they say.

        Of the errors of all of them, the first in the error order is answered.
        """
        refusals = []
        for index, booking in enumerate(placed):
            try:
                self.require_bookable(
                    booking.room, booking.start, booking.end, booking.person,
                    booking.people, moving, planned=placed[:index])
            except Refused as refusal:
                refusals.append(refusal)
        if refusals:
            raise first_in_order(refusals)

    def require_booking(self, number):
        """The booking of that number; refuses with unknown_booking if none."""
        return require_entry(self._bookings, number, "unknown_booking")

    def cancel(self, number):
        booking = self.require_booking(number)
        self._require_not_past(booking.start)
        self._end_booking(booking)

    def cancel_series(self, number):
        """Cancels what can still be cancelled of a series; returns how many."""
        left = self.require_series(number)
        for booking in left:
            self._end_booking(booking)
        return len(left)

    def require_series(self, number):
        """The bookings of that series that have not started before now.

        Refuses with unknown_series if there is none.
        """
        left = [b for b in self._bookings.values()
                if b.series == number and not self._is_past(b.start)]
        if not isinstance(number, int) or not left:
            raise Refused("unknown_series")
        return left

    def _add_booking(self, booking):
        """Enters a new booking that has passed `require_bookable`."""
        self._last_number = booking.number
        self._put_booking("booked", booking)

    def _put_booking(self, kind, booking):
        """Creates or moves a booking; the only way to do so, as it tells.

        One that gets a new place or time is no longer confirmed.
        """
        before = self._bookings.get(booking.number)
        if before and before.place_and_time != booking.place_and_time:
            booking = replace(booking, confirmed=False)
        self._bookings[booking.number] = booking
        self._unsent.append(Message(kind, booking))

    def _end_booking(self, booking):
        """Removes a booking; the only way to do so, as it tells.

        Of a booking that started before the present time nobody is told.
        """
        del self._bookings[booking.number]
        if not self._is_past(booking.start):
            self._unsent.append(Message("cancelled", booking))

    def send_messages(self):
        """Sends the messages of one command, in the order of booking numbers."""
        self._sent += sorted(self._unsent, key=lambda m: m.booking.number)
        self._unsent.clear()

    def messages_to(self, person):
        """The messages sent to that person, oldest first."""
        return [m for m in self._sent if m.booking.person == person]

    def minutes_booked_by(self, persons):
        """The minutes these persons have booked, over all rooms and times."""
        return sum(b.minutes
                   for b in self._bookings.values() if b.person in persons)

    def minutes_used(self, room, week):
        """How many minutes of that week the room is booked.

        Bookings of a joined room it is a part of count too.
        """
        return minutes_in_week(
            (b for b in self._bookings.values()
             if self._rooms[b.room].counts_for(room)),
            week)

    def bookings_in(self, room):
        """The bookings of a room, in no promised order."""
        return [b for b in self._bookings.values() if b.room == room]

    def bookings_on(self, day):
        """The bookings of a day in all rooms, in no promised order.

        A booking lies within one day, so its start tells its day.
        """
        return [b for b in self._bookings.values()
                if day_containing(b.start) == day]
