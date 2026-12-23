"""The rooms, bookings, blocks, waiting requests and messages in memory."""
from collections import Counter
from dataclasses import dataclass, replace
from itertools import count

from errors import (BAD_VALUE, BLOCKED, EXISTS, NOTHING_FREE, OUTSIDE_HOURS,
                    OVER_QUOTA, PAST, TAKEN, TOO_SMALL, UNKNOWN_BLOCK,
                    UNKNOWN_BOOKING, UNKNOWN_ROOM, UNKNOWN_SERIES,
                    UNKNOWN_WAITING, Refused)
from values import MINUTES_PER_DAY, MINUTES_PER_WEEK


@dataclass(frozen=True)
class Room:
    name: str
    seats: int
    gap: int = 0  # minutes to keep free between two bookings
    parts: frozenset = frozenset()  # names of the rooms a joined one is of

    @property
    def is_joined(self):
        return bool(self.parts)

    @property
    def occupies(self):
        """The names of the single rooms that using this room takes up."""
        return self.parts or frozenset([self.name])

    @property
    def counts_for(self):
        """The names of the rooms whose usage a booking of this room adds to."""
        return self.parts | {self.name}

    def is_in_the_way_of(self, other):
        """Whether using one of the two rooms uses some of the other."""
        return not self.occupies.isdisjoint(other.occupies)


@dataclass(frozen=True)
class Hours:
    """The opening hours of every day, in minutes from its beginning."""
    open: int
    close: int

    def on(self, day):
        """The open span of that day, in minutes from the start of day 0."""
        midnight = day * MINUTES_PER_DAY
        return midnight + self.open, midnight + self.close

    def include(self, start, end):
        """Whether the span lies within one day and is open all through."""
        opening, closing = self.on(start // MINUTES_PER_DAY)
        return opening <= start and end <= closing


class Timed:
    """What takes up a room from its `start` up to its `end`."""

    def blocked_span(self, gap):
        """The time no booking may overlap if it has to keep `gap` minutes."""
        return self.start - gap, self.end + gap

    def is_in_the_way(self, start, end, gap):
        """Whether the span overlaps or leaves less than `gap` minutes."""
        blocked_start, blocked_end = self.blocked_span(gap)
        return blocked_start < end and start < blocked_end


@dataclass(frozen=True)
class Booking(Timed):
    number: int
    room: str
    start: int
    end: int
    person: str
    people: int
    series: int | None = None  # the number of its series, if it is in one
    confirmed: bool = False

    @property
    def minutes(self):
        return self.end - self.start

    @property
    def day(self):
        """The day it lies on; a booking never reaches into a second one."""
        return self.start // MINUTES_PER_DAY

    @property
    def week(self):
        """The week it lies in; a booking never reaches into a second one."""
        return self.start // MINUTES_PER_WEEK

    def is_at_place_of(self, other):
        """Whether both are in the same room at the same time."""
        return ((self.room, self.start, self.end)
                == (other.room, other.start, other.end))

    def at_place_of(self, other):
        """This booking, put to the room and time of the other one."""
        return replace(self, room=other.room, start=other.start, end=other.end)


@dataclass(frozen=True)
class Block(Timed):
    """A time in which a room is closed, for repairs."""
    room: str
    start: int
    end: int

    def overlaps(self, booking):
        """Whether the booking reaches into it, leaving the gap aside."""
        return booking.is_in_the_way(self.start, self.end, gap=0)


@dataclass(frozen=True)
class Message:
    """What a person is told about one of their bookings."""
    kind: str  # "booked", "moved" or "cancelled"
    booking: int
    room: str
    start: int
    end: int


def _numbered(things, number, unknown):
    """The thing with that number; refused with `unknown` if there is none."""
    # A list or object cannot be a dictionary key, so test the type first.
    if not isinstance(number, (int, float)) or number not in things:
        raise Refused(unknown)
    return things[number]


def _renamed(things, person, name):
    """The numbered bookings or requests, with those of `person` under `name`.

    The order stays.
    """
    return {number: replace(thing, person=name)
            if thing.person == person else thing
            for number, thing in things.items()}


def _without(span, blocked):
    """The parts of `span` outside all `blocked` spans, the earliest first."""
    start, end = span
    parts = []
    for blocked_start, blocked_end in sorted(blocked):
        if start < min(blocked_start, end):
            parts.append((start, min(blocked_start, end)))
        start = max(start, blocked_end)
    if start < end:
        parts.append((start, end))
    return parts


class Store:
    def __init__(self):
        self._rooms = {}
        self._bookings = {}
        self._numbers = count(1)
        self._series_numbers = count(1)
        # number -> booking still without number; the lowest number first
        self._waiting = {}
        self._waiting_numbers = count(1)
        self._blocks = {}  # number -> block that has not ended
        self._block_numbers = count(1)
        self._hours = Hours(0, MINUTES_PER_DAY)
        self._quotas = {}  # person -> minutes per week; absent is no limit
        self._messages = []  # (person, message) as sent, the oldest first
        self._unsent = {}  # booking number -> (person, message)
        self._now = 0  # the present time
        # How many minutes before its start a booking must be confirmed;
        # None if no confirmation is needed.
        self._confirm_minutes = None

    @property
    def now(self):
        return self._now

    def advance_to(self, time):
        """Set the present time, which must not be earlier than before.

        Waiting requests that would start before it end. Bookings that were
        not confirmed in time are cancelled.
        """
        self._now = time
        self._waiting = {number: wanted
                         for number, wanted in self._waiting.items()
                         if not self._starts_in_past(wanted)}
        self._cancel_unconfirmed()

    def _cancel_unconfirmed(self):
        if self._confirm_minutes is None:
            return
        for booking in list(self._bookings.values()):
            if self._is_overdue(booking):
                self._end(booking)

    def _is_overdue(self, booking):
        """Whether it should have been confirmed by now, but was not.

        Never true for a booking that started before now. Only to be asked
        while confirmation is needed.
        """
        return (not booking.confirmed
                and not self._starts_in_past(booking)
                and booking.start < self._now + self._confirm_minutes)

    def set_confirm(self, minutes):
        """Set how early to confirm and return what was valid until now.

        None stands for no confirmation.
        """
        before, self._confirm_minutes = self._confirm_minutes, minutes
        return before

    def confirm(self, number):
        booking = self._booking(number)
        self._check_not_past(booking)
        self._bookings[booking.number] = replace(booking, confirmed=True)

    def _starts_in_past(self, thing):
        """Whether the booking or block starts before the present time."""
        return thing.start < self._now

    def _check_not_past(self, *things):
        if any(self._starts_in_past(thing) for thing in things):
            raise Refused(PAST)

    def set_hours(self, opening, closing):
        """Set the opening hours and return those valid until now."""
        before, self._hours = self._hours, Hours(opening, closing)
        return before

    def set_quota(self, person, minutes):
        """Set the person's quota and return the one valid until now.

        None stands for no limit.
        """
        before = self._quotas.get(person)
        self._quotas[person] = minutes
        return before

    def rename_person(self, person, name):
        """Put all that is kept for `person` under `name`, without messages.

        If `name` is in use already, its quota stays, unless it has none.
        """
        self._bookings = _renamed(self._bookings, person, name)
        self._waiting = _renamed(self._waiting, person, name)
        self._messages = [(name if to == person else to, message)
                          for to, message in self._messages]
        old_quota = self._quotas.pop(person, None)
        if self._quotas.get(name) is None:
            self._quotas[name] = old_quota

    def add_room(self, name, seats):
        self._put_new_room(Room(name, seats))

    def join_rooms(self, name, parts):
        """Add a room that consists of the rooms named in the set `parts`."""
        if any(room.is_joined and room.name in parts
               for room in self._rooms.values()):
            raise Refused(BAD_VALUE)
        for part in parts:
            self._check_room(part)
        seats = sum(self._rooms[part].seats for part in parts)
        self._put_new_room(Room(name, seats, parts=parts))

    def _put_new_room(self, room):
        if room.name in self._rooms:
            raise Refused(EXISTS)
        self._rooms[room.name] = room

    def remove_room(self, name):
        """Remove the room along with all that belongs to it.

        Its bookings are cancelled, those that started in the past without a
        message. Its waiting requests and blocks end.
        Every joined room that it is a part of is removed in the same way.
        """
        self._check_room(name)
        for room in self.rooms():
            if name in room.parts:
                self.remove_room(room.name)
        for booking in self.bookings_in(name):
            self._discard(booking)
        for number, _ in self.waiting_for(name):
            self.cancel_waiting(number)
        for number, _ in self.blocks_in(name):
            self.end_block(number)
        del self._rooms[name]

    def set_gap(self, room, minutes):
        """Set the room's gap and return the one valid until now."""
        self._check_room(room)
        before = self._rooms[room].gap
        self._rooms[room] = replace(self._rooms[room], gap=minutes)
        return before

    def rooms(self):
        """All rooms, in the order of every list of rooms in an answer."""
        return sorted(self._rooms.values(),
                      key=lambda room: (-room.seats, room.name))

    def usage(self, week):
        """The (room name, booked minutes) of that week, for every room."""
        minutes = Counter()
        for booking in self._bookings.values():
            if booking.week == week:
                for name in self._rooms[booking.room].counts_for:
                    minutes[name] += booking.minutes
        return [(room.name, minutes[room.name]) for room in self.rooms()]

    def book(self, room, start, end, person, people):
        planned = self._plan(room, [(start, end)], person, people)
        return self._add(planned[0])

    def book_series(self, room, spans, person, people):
        """Book all spans as one series, or none of them.

        Returns the number of the series and its bookings, in the order of
        `spans`.
        """
        planned = self._plan(room, spans, person, people)
        series = next(self._series_numbers)
        return series, [self._add(replace(b, series=series)) for b in planned]

    def _plan(self, room, spans, person, people):
        """Check the spans in turn, each given the ones before.

        Returns bookings that have no number yet and changes nothing.
        """
        planned = []
        for start, end in spans:
            booking = Booking(None, room, start, end, person, people)
            self._check_placement(booking, planned=planned)
            planned.append(booking)
        return planned

    def _add(self, planned):
        booking = replace(planned, number=next(self._numbers))
        self._bookings[booking.number] = booking
        self._note("booked", booking)
        return booking

    def add_waiting(self, room, start, end, person, people):
        """Keep a request that is `taken` for now and return its number."""
        number = next(self._waiting_numbers)
        self._waiting[number] = Booking(
            None, room, start, end, person, people)
        return number

    def cancel_waiting(self, number):
        _numbered(self._waiting, number, UNKNOWN_WAITING)
        del self._waiting[number]

    def waiting_for(self, room):
        """The room's (number, request) pairs, the highest number first."""
        return self._numbered_in(room, self._waiting)

    def add_block(self, room, start, end):
        """Close the room for that time and return the number of the block.

        Cancels every overlapping booking of the rooms that are in its way,
        except those that started in the past.
        """
        self._check_room(room)
        block = Block(room, start, end)
        self._check_not_past(block)
        number = next(self._block_numbers)
        self._blocks[number] = block
        for booking in self._in_the_way_of(room, self._bookings.values()):
            if block.overlaps(booking) and not self._starts_in_past(booking):
                self._end(booking)
        return number

    def end_block(self, number):
        _numbered(self._blocks, number, UNKNOWN_BLOCK)
        del self._blocks[number]

    def blocks_in(self, room):
        """The room's (number, block) pairs, the highest number first."""
        return self._numbered_in(room, self._blocks)

    def _numbered_in(self, room, things):
        """The room's pairs of `things`, which are kept by rising number."""
        self._check_room(room)
        return [(number, thing)
                for number, thing in reversed(things.items())
                if thing.room == room]

    def book_waiting(self):
        """Try each waiting request once, in the order of their numbers.

        To be called once after each accepted command.
        """
        for number, wanted in list(self._waiting.items()):
            try:
                self._check_placement(wanted)
            except Refused:
                continue
            del self._waiting[number]
            self._add(wanted)

    def move(self, number, room, start, end):
        """Give a booking a new room and time."""
        self._check_room(room)
        booking = self._booking(number)
        self._check_not_past(booking)
        moved = replace(booking, room=room, start=start, end=end)
        self._check_placement(moved)
        self._put_moved(moved)
        return moved

    def swap(self, first, second):
        """Let two different bookings exchange their rooms and times.

        Returns both as they are afterwards.
        """
        one, other = self._booking(first), self._booking(second)
        self._check_not_past(one, other)
        swapped = [one.at_place_of(other), other.at_place_of(one)]
        self._check_placement(*swapped)
        for moved in swapped:
            self._put_moved(moved)
        return swapped

    def _put_moved(self, moved):
        """Keep a moved booking; at a new place it is not confirmed."""
        if not moved.is_at_place_of(self._bookings[moved.number]):
            moved = replace(moved, confirmed=False)
        self._bookings[moved.number] = moved
        self._note("moved", moved)

    def _check_placement(self, *placed, planned=()):
        """Refuse bookings that may not be put to their rooms and times.

        Those in `placed` are put there together. One that has a number is
        being moved: it leaves its old time, so that is no obstacle and does
        not count for the quota. Those in `planned` are about to be made
        before them, so they are and do.

        Each rule is tried on all of `placed` before the next one, so the
        answer is the error that comes first in the order of errors.
        """
        for booking in placed:
            self._check_room(booking.room)
        leaving = {b.number for b in placed}
        staying = [b for b in self._bookings.values()
                   if b.number not in leaving]
        afterwards = [*staying, *planned, *placed]
        rules = (
            (PAST, self._is_past),
            (TOO_SMALL, self._is_too_small),
            (OUTSIDE_HOURS, self._is_outside_hours),
            (BLOCKED, self._is_blocked),
            (OVER_QUOTA, self._is_over_quota),
            (TAKEN, self._is_taken),
        )
        for code, is_broken in rules:
            if any(is_broken(booking, afterwards) for booking in placed):
                raise Refused(code)

    # The rules. Each takes a booking and all bookings as they would be
    # afterwards, that booking among them.

    def _is_past(self, booking, afterwards):
        return self._starts_in_past(booking)

    def _is_too_small(self, booking, afterwards):
        return booking.people > self._rooms[booking.room].seats

    def _is_outside_hours(self, booking, afterwards):
        return not self._hours.include(booking.start, booking.end)

    def _is_blocked(self, booking, afterwards):
        return self._keeps_too_close(booking, self._blocks.values())

    def _is_over_quota(self, booking, afterwards):
        """Whether its person would have too many minutes in its week."""
        quota = self._quotas.get(booking.person)
        if quota is None:
            return False
        return quota < sum(
            b.minutes for b in afterwards
            if b.person == booking.person and b.week == booking.week)

    def _is_taken(self, booking, afterwards):
        others = (b for b in afterwards if b is not booking)
        return self._keeps_too_close(booking, others)

    def _keeps_too_close(self, booking, things):
        """Whether it overlaps or misses the gap to any of these.

        `things` are bookings or blocks, of any rooms.
        """
        return any(
            thing.is_in_the_way(booking.start, booking.end,
                                self._gap_between(booking.room, thing.room))
            for thing in self._in_the_way_of(booking.room, things))

    def _in_the_way_of(self, room, things):
        """Those of the bookings or blocks whose room is in the way of `room`.

        It is a new list, so bookings can be cancelled while going through it.
        """
        wanted = self._rooms[room]
        return [thing for thing in things
                if self._rooms[thing.room].is_in_the_way_of(wanted)]

    def _gap_between(self, one, other):
        """The minutes to keep between bookings of these two rooms."""
        return max(self._rooms[one].gap, self._rooms[other].gap)

    def free_times(self, room, day):
        """The longest spans of the day in which a booking would be accepted.

        It has to agree with `_check_placement` on every rule about time.
        """
        self._check_room(room)
        things = [*self._bookings.values(), *self._blocks.values()]
        taken = [thing.blocked_span(self._gap_between(room, thing.room))
                 for thing in self._in_the_way_of(room, things)]
        past = [(0, self._now)]
        return _without(self._hours.on(day), taken + past)

    def earliest_free(self, people, minutes, day):
        """The room and start of the earliest possible booking on that day.

        Of several rooms free at that time, it is the first one in `rooms`.
        """
        found = [(start, room.name)
                 for room in self.rooms() if room.seats >= people
                 for start, end in self.free_times(room.name, day)
                 if end - start >= minutes]
        if not found:
            raise Refused(NOTHING_FREE)
        # By start alone: `min` keeps the order of the rooms among equals.
        start, room = min(found, key=lambda entry: entry[0])
        return room, start

    def cancel(self, number):
        booking = self._booking(number)
        self._check_not_past(booking)
        self._end(booking)

    def _end(self, booking):
        del self._bookings[booking.number]
        self._note("cancelled", booking)

    def _discard(self, booking):
        """End a booking of a room that goes; a past one without a message."""
        if self._starts_in_past(booking):
            del self._bookings[booking.number]
        else:
            self._end(booking)

    def cancel_series(self, number):
        """Cancel what is left of the series and return how many that were.

        Bookings that started in the past stay and are not counted.
        """
        # Bookings outside any series must not match a `number` of None.
        left = [b for b in self._bookings.values()
                if b.series is not None and b.series == number
                and not self._starts_in_past(b)]
        if not left:
            raise Refused(UNKNOWN_SERIES)
        for booking in left:
            self._end(booking)
        return len(left)

    def _note(self, kind, booking):
        """Prepare the message about a booking that was just changed."""
        message = Message(
            kind, booking.number, booking.room, booking.start, booking.end)
        self._unsent[booking.number] = booking.person, message

    def send_messages(self):
        """Send what was noted, in the order of the booking numbers.

        To be called once at the end of each command.
        """
        self._messages.extend(
            sent for _, sent in sorted(self._unsent.items()))
        self._unsent.clear()

    def messages_to(self, person):
        """The messages sent to the person, the oldest first."""
        return [message for to, message in self._messages if to == person]

    def _booking(self, number):
        return _numbered(self._bookings, number, UNKNOWN_BOOKING)

    def minutes_booked_by_persons_of(self, bookings):
        """The minutes of all bookings of anyone who has one of `bookings`."""
        persons = {booking.person for booking in bookings}
        return sum(b.minutes
                   for b in self._bookings.values() if b.person in persons)

    def _check_room(self, room):
        if room not in self._rooms:
            raise Refused(UNKNOWN_ROOM)

    def bookings_in(self, room):
        """The room's bookings, the earliest first."""
        self._check_room(room)
        found = [b for b in self._bookings.values() if b.room == room]
        return sorted(found, key=lambda booking: booking.start)

    def bookings_on(self, day):
        """The bookings of that day in all rooms, the earliest first.

        Those with the same start are in the order of `rooms`.
        """
        found = [b for room in self.rooms()
                 for b in self.bookings_in(room.name) if b.day == day]
        # A stable sort: it keeps the order of the rooms among equals.
        return sorted(found, key=lambda booking: booking.start)
