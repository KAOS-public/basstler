"""The rooms, bookings, waiting requests and blocks, kept in memory.

Bookings are written only by `_put` and removed only by `_end`, which see to it
that their persons get messages.
Which bookings are confirmed is kept by their numbers. `_put` takes this back
from a booking that gets a new place or time.
A waiting request is a Booking that has no number yet, kept under its waiting
number.
A block is kept under its block number until it is ended.
A joined room takes up the space of its parts. What is booked or blocked is kept
under one room, but counts for every room that is in its way.
"""
from dataclasses import dataclass, replace
from itertools import count

from outbox import Outbox
from refusal import Refused
from values import MINUTES_PER_DAY, week_of

# The errors of a booking that does not fit, in the order they are answered.
FIT_ERRORS = ("past", "too_small", "outside_hours", "blocked")


class Span:
    """What takes a room from its `start` to its `end`."""

    def blocked_span(self, gap):
        """The time that no other booking may reach into."""
        return self.start - gap, self.end + gap

    def is_closer_than(self, gap, start, end):
        """Whether less than `gap` minutes lie between it and this time.

        An overlapping time is too close whatever the gap.
        """
        blocked_from, blocked_to = self.blocked_span(gap)
        return blocked_from < end and start < blocked_to


@dataclass(frozen=True)
class Booking(Span):
    number: int
    room: str
    start: int
    end: int
    person: str
    people: int
    series: int | None = None

    @property
    def minutes(self):
        return self.end - self.start

    @property
    def place(self):
        """Where and when it is."""
        return self.room, self.start, self.end


@dataclass(frozen=True)
class Room:
    name: str
    seats: int
    gap: int = 0
    parts: tuple = ()  # the names of the rooms a joined room consists of

    @property
    def spaces(self):
        """The names of the unjoined rooms whose space it takes up."""
        return frozenset(self.parts or (self.name,))


@dataclass(frozen=True)
class Block(Span):
    """A time for which a room is closed."""
    room: str
    start: int
    end: int


@dataclass(frozen=True)
class Hours:
    """The opening hours of every day, in minutes from its beginning."""
    open: int
    close: int

    def on_day(self, day):
        """When the room opens and closes on that day."""
        midnight = day * MINUTES_PER_DAY
        return midnight + self.open, midnight + self.close

    def cover(self, start, end):
        """Whether the time lies within the opening hours of a single day."""
        opening, closing = self.on_day(start // MINUTES_PER_DAY)
        return opening <= start and end <= closing


def _renamed(entries, person, name):
    """The numbered bookings or requests, with those of `person` renamed."""
    return {
        number: replace(entry, person=name) if entry.person == person else entry
        for number, entry in entries.items()}


class Store:
    def __init__(self):
        self._rooms = {}
        self._bookings = {}
        # (person, minutes) pairs, not a dict: a `person` need not be hashable.
        self._quotas = []
        self._numbers = count(1)
        self._series_numbers = count(1)
        self._waiting = {}  # waiting number -> request, lowest number first
        self._waiting_numbers = count(1)
        self._blocks = {}  # block number -> Block, lowest number first
        self._block_numbers = count(1)
        self._hours = Hours(0, MINUTES_PER_DAY)
        self._confirmed = set()  # booking numbers
        # How long before its start a booking must be confirmed, or None.
        self._confirm_minutes = None
        self.now = 0  # the present time, set only by `set_now`
        self.outbox = Outbox()

    def set_now(self, time):
        """Sets the present time, which never goes back.

        Waiting requests that would start before it end, and bookings that
        were not confirmed in time are cancelled.
        """
        self.now = time
        for number, request in list(self._waiting.items()):
            if self._is_past(request.start):
                del self._waiting[number]
        self._cancel_unconfirmed()

    def _cancel_unconfirmed(self):
        """Cancels the unconfirmed bookings that are about to start."""
        if self._confirm_minutes is None:
            return
        deadline = self.now + self._confirm_minutes
        for booking in list(self._bookings.values()):
            if (booking.number not in self._confirmed
                    and not self._is_past(booking.start)
                    and booking.start < deadline):
                self._end(booking)

    def set_confirm(self, minutes):
        """Sets how early to confirm and returns what was valid until now.

        None stands for no confirmation needed.
        """
        before, self._confirm_minutes = self._confirm_minutes, minutes
        return before

    def confirm(self, number):
        self._confirmed.add(self._booking_to_come(number).number)

    def _is_past(self, start):
        return start < self.now

    def _check_not_past(self, start):
        if self._is_past(start):
            raise Refused("past")

    def set_hours(self, opening, closing):
        """Sets the opening hours and returns those valid until now."""
        before, self._hours = self._hours, Hours(opening, closing)
        return before

    def set_quota(self, person, minutes):
        """Sets a person's weekly quota and returns the one valid until now.

        None stands for no limit.
        """
        before = self._quota_of(person)
        others = [(p, m) for p, m in self._quotas if p != person]
        self._quotas = [*others, (person, minutes)]
        return before

    def _quota_of(self, person):
        return next((m for p, m in self._quotas if p == person), None)

    def rename_person(self, person, name):
        """Gives a person a new name, without sending a message.

        If the name is someone's already, the two become one person, who has
        the quota of the name, or that of `person` if the name has none.
        """
        quota_of_name = self._quota_of(name)
        quota_of_person = self.set_quota(person, None)
        self.set_quota(
            name,
            quota_of_person if quota_of_name is None else quota_of_name)
        self._bookings = _renamed(self._bookings, person, name)
        self._waiting = _renamed(self._waiting, person, name)
        self.outbox.rename(person, name)

    def add_room(self, room, seats):
        self._keep_new_room(Room(room, seats))

    def join_rooms(self, room, parts):
        """Adds a room that consists of these different rooms."""
        if any(part in self._rooms and self._rooms[part].parts
               for part in parts):
            raise Refused("bad_value")
        for part in parts:
            self._check_room(part)
        seats = sum(self._rooms[part].seats for part in parts)
        self._keep_new_room(Room(room, seats, parts=tuple(parts)))

    def _keep_new_room(self, room):
        if room.name in self._rooms:
            raise Refused("exists")
        self._rooms[room.name] = room

    def remove_room(self, room):
        """Removes a room and every joined room it is a part of."""
        self._check_room(room)
        joined = [r.name for r in self._rooms.values() if room in r.parts]
        for name in [*joined, room]:
            self._remove_one_room(name)

    def _remove_one_room(self, room):
        """Removes a room with all that belongs to it.

        Its bookings are cancelled, its waiting requests and blocks end.
        Bookings that have started are removed without a message.
        """
        for booking in self.bookings_in(room):
            if self._is_past(booking.start):
                del self._bookings[booking.number]
            else:
                self._end(booking)
        for entries in (self._waiting, self._blocks):
            for number, _ in self._numbered_in(entries, room):
                del entries[number]
        del self._rooms[room]

    def set_gap(self, room, minutes):
        """Sets the gap of a room and returns the one valid until now."""
        self._check_room(room)
        before = self._rooms[room].gap
        self._rooms[room] = replace(self._rooms[room], gap=minutes)
        return before

    def rooms(self):
        """All rooms, in the order every list of rooms is answered."""
        return sorted(self._rooms.values(), key=lambda r: (-r.seats, r.name))

    def book(self, room, start, end, person, people):
        """Books the room and returns the new booking."""
        [booking] = self._plan(room, [(start, end)], person, people)
        return self._add(booking)

    def book_series(self, room, spans, person, people):
        """Books the room at all these times, or at none of them.

        Returns the number of the series and its new bookings.
        """
        planned = self._plan(room, spans, person, people)
        series = next(self._series_numbers)
        return series, [self._add(replace(booking, series=series))
                        for booking in planned]

    def _plan(self, room, spans, person, people):
        """Checks new bookings without writing any.

        They get their numbers only when they are added.
        """
        return self._check_places(
            Booking(None, room, start, end, person, people)
            for start, end in spans)

    def _add(self, booking):
        """Gives a planned booking its number and writes it."""
        numbered = replace(booking, number=next(self._numbers))
        return self._put("booked", numbered)

    def wait(self, room, start, end, person, people):
        """Keeps a request for later and returns its waiting number."""
        number = next(self._waiting_numbers)
        self._waiting[number] = Booking(
            None, room, start, end, person, people)
        return number

    def book_waiting(self):
        """Tries every waiting request once, in the order of their numbers."""
        for number, request in list(self._waiting.items()):
            try:
                self._check_places([request])
            except Refused:
                continue
            del self._waiting[number]
            self._add(request)

    def waiting_in(self, room):
        """The (number, request) pairs of a room, lowest number first."""
        return self._numbered_in(self._waiting, room)

    def cancel_waiting(self, number):
        self._remove_numbered(self._waiting, number, "unknown_waiting")

    def block(self, room, start, end):
        """Closes a room for a time and returns the number of the block.

        The bookings in its way that overlap this time are cancelled, unless
        they have started.
        """
        self._check_room(room)
        self._check_not_past(start)
        for booking in self._in_the_way_of(self._bookings.values(), room):
            # With a gap of 0 only an overlapping booking is too close.
            if (not self._is_past(booking.start)
                    and booking.is_closer_than(0, start, end)):
                self._end(booking)
        number = next(self._block_numbers)
        self._blocks[number] = Block(room, start, end)
        return number

    def unblock(self, number):
        self._remove_numbered(self._blocks, number, "unknown_block")

    def blocks_in(self, room):
        """The (number, block) pairs of a room, lowest number first."""
        return self._numbered_in(self._blocks, room)

    def _numbered_in(self, entries, room):
        self._check_room(room)
        return [(number, entry) for number, entry in entries.items()
                if entry.room == room]

    def _remove_numbered(self, entries, number, error):
        # A list cannot be a dictionary key and true equals 1: neither names
        # an entry.
        if (isinstance(number, bool) or not isinstance(number, (int, float))
                or number not in entries):
            raise Refused(error)
        del entries[number]

    def move(self, number, room, start, end):
        """Gives a booking a new place and time and returns it as it is then."""
        self._check_room(room)
        booking = self._booking_to_come(number)
        moved = replace(booking, room=room, start=start, end=end)
        self._check_places([moved], moving=[booking])
        return self._put("moved", moved)

    def swap(self, first, second):
        """Lets two bookings exchange their rooms and times.

        Returns both as they are then.
        """
        old = [self._booking(first), self._booking(second)]
        for booking in old:
            self._check_not_past(booking.start)
        new = [replace(booking, room=other.room,
                       start=other.start, end=other.end)
               for booking, other in zip(old, reversed(old))]
        self._check_fits(new)
        self._check_places(new, moving=old, one_person=False)
        return [self._put("moved", booking) for booking in new]

    def _check_fits(self, bookings):
        """Refuses bookings of which any does not fit its place.

        Of their errors, the one that comes first in the order is answered.
        """
        errors = [error for error in map(self._fit_error, bookings) if error]
        if errors:
            raise Refused(min(errors, key=FIT_ERRORS.index))

    def _fit_error(self, booking):
        try:
            self._check_fit(booking)
        except Refused as refusal:
            return str(refusal)
        return None

    def _check_places(self, new, moving=(), one_person=True):
        """Refuses bookings that may not be put there, else returns them.

        Every command that puts a booking to a time has to pass this check.
        The old times of the bookings that are `moving` are no obstacle and do
        not count for a quota. The `new` bookings are checked one by one, each
        as if those before it were written.
        Unless they all fit their places, as `_check_fits` sees to, they have
        to be of one room and come in the order of time. `one_person` says
        that they are all of the same person.
        A rule about the time of a booking has to hold in `free_times` too.
        """
        new = iter(new)
        checked, taken = [], False
        for booking in new:
            self._check_fit(booking)
            try:
                self._check_quota(booking, moving, checked)
            except Refused:
                self._check_later_blocks(new)
                raise
            taken = taken or self._is_taken(booking, moving, checked)
            # `taken` has to wait: a later booking may be over the quota.
            # Without a quota nothing can come before `taken` any more.
            if taken and one_person and self._quota_of(booking.person) is None:
                break
            checked.append(booking)
        if taken:
            self._check_later_blocks(new)
            raise Refused("taken")
        return checked

    def _check_fit(self, booking):
        """Refuses a booking that its room can never take at this time."""
        self._check_room(booking.room)
        self._check_not_past(booking.start)
        if booking.people > self._rooms[booking.room].seats:
            raise Refused("too_small")
        if not self._hours.cover(booking.start, booking.end):
            raise Refused("outside_hours")
        self._check_blocks(booking)

    def _check_blocks(self, booking):
        if any(block.is_closer_than(
                   self._gap_between(booking.room, block.room),
                   booking.start, booking.end)
               for block in self._blocks_in_the_way_of(booking.room)):
            raise Refused("blocked")

    def _check_later_blocks(self, later):
        """Refuses with `blocked`, which comes before quota and `taken`.

        `later` are the bookings not checked yet. They may be very many, so
        this stops where the gap after the last block of their room has ended.
        """
        for booking in later:
            ends = [
                b.blocked_span(self._gap_between(booking.room, b.room))[1]
                for b in self._blocks_in_the_way_of(booking.room)]
            if booking.start >= max(ends, default=0):
                return
            self._check_blocks(booking)

    def _check_quota(self, booking, moving, planned):
        """Refuses a booking that brings its person over the weekly quota."""
        quota = self._quota_of(booking.person)
        if quota is None:
            return
        week = week_of(booking.start)
        kept = [b for b in self._bookings.values() if b not in moving]
        minutes = sum(
            b.minutes for b in [*kept, *planned, booking]
            if b.person == booking.person and week_of(b.start) == week)
        if minutes > quota:
            raise Refused("over_quota")

    def _is_taken(self, booking, moving, planned):
        kept = [b for b in self._bookings.values() if b not in moving]
        return any(
            b.is_closer_than(self._gap_between(booking.room, b.room),
                             booking.start, booking.end)
            for b in self._in_the_way_of([*kept, *planned], booking.room))

    def _in_the_way_of(self, entries, room):
        """The bookings or blocks among `entries` that count for this room."""
        self._check_room(room)
        spaces = self._rooms[room].spaces
        return [entry for entry in entries
                if spaces & self._rooms[entry.room].spaces]

    def _blocks_in_the_way_of(self, room):
        return self._in_the_way_of(self._blocks.values(), room)

    def _gap_between(self, room, other):
        """The gap a booking of `room` keeps from what `other` has in its way.

        That is a booking or a block. For one and the same room this is its
        own gap.
        """
        return max(self._rooms[room].gap, self._rooms[other].gap)

    def free_times(self, room, day):
        """The longest stretches of a day in which the room can be booked.

        They are (start, end) pairs, earliest first, none of them before now.
        Rules about people do not count here.
        """
        booked = self._in_the_way_of(self._bookings.values(), room)
        closed = sorted(
            entry.blocked_span(self._gap_between(room, entry.room))
            for entry in [*booked, *self._blocks_in_the_way_of(room)])
        opening, closing = self._hours.on_day(day)
        start = max(opening, self.now)
        stretches = []
        for blocked_from, blocked_to in closed:
            stretches.append((start, min(blocked_from, closing)))
            start = max(start, blocked_to)
        stretches.append((start, closing))
        return [(start, end) for start, end in stretches if start < end]

    def earliest_free(self, people, minutes, day):
        """The room and start of the earliest booking possible on that day.

        Of several rooms free at that time, it is the first of `rooms`.
        """
        found = [
            (start, room.name)
            for room in self.rooms() if room.seats >= people
            for start, end in self.free_times(room.name, day)
            if end - start >= minutes]
        if not found:
            raise Refused("nothing_free")
        # Only the start is compared, so that the first of equals wins.
        start, room = min(found, key=lambda entry: entry[0])
        return room, start

    def cancel(self, number):
        self._end(self._booking_to_come(number))

    def cancel_series(self, number):
        """Cancels what is left of a series and returns how many that were.

        Bookings that have started stay and are not counted.
        """
        found = self._bookings_of_series(number)
        for booking in found:
            self._end(booking)
        return len(found)

    def _put(self, kind, booking):
        """Writes a new or changed booking and returns it."""
        before = self._bookings.get(booking.number)
        if before is not None and before.place != booking.place:
            self._confirmed.discard(booking.number)
        self._bookings[booking.number] = booking
        self.outbox.note(kind, booking)
        return booking

    def _end(self, booking):
        del self._bookings[booking.number]
        self.outbox.note("cancelled", booking)

    def _booking(self, number):
        # A list or an object cannot be a dictionary key, so test the type.
        if not isinstance(number, (int, float)) or number not in self._bookings:
            raise Refused("unknown_booking")
        return self._bookings[number]

    def _booking_to_come(self, number):
        """The booking of this number, which has not started before now."""
        booking = self._booking(number)
        self._check_not_past(booking.start)
        return booking

    def _bookings_of_series(self, number):
        # None marks a booking without series and true equals 1: neither
        # names a series.
        """The bookings of a series that have not started, at least one."""
        found = [b for b in self._bookings.values()
                 if b.series is not None and b.series == number
                 and not self._is_past(b.start)]
        if isinstance(number, bool) or not found:
            raise Refused("unknown_series")
        return found

    def bookings_in(self, room):
        """The bookings of a room, sorted by start."""
        self._check_room(room)
        found = [b for b in self._bookings.values() if b.room == room]
        return sorted(found, key=lambda b: b.start)

    def day_plan(self, day):
        """(booking, whether it is confirmed) of all bookings of a day.

        Sorted by start; those with the same start come in the order of `rooms`.
        """
        rank = {room.name: index for index, room in enumerate(self.rooms())}
        # A booking lies within one day, so its start tells its day.
        found = sorted(
            (b for b in self._bookings.values()
             if b.start // MINUTES_PER_DAY == day),
            key=lambda b: (b.start, rank[b.room]))
        return [(b, b.number in self._confirmed) for b in found]

    def _check_room(self, room):
        if room not in self._rooms:
            raise Refused("unknown_room")

    def usage(self, week):
        """(room name, booked minutes) of that week for every room.

        The rooms come in the order of `rooms`. A booking of a joined room
        counts for its parts too, but not the other way round.
        """
        # A booking lies within one day, so its start tells its week.
        booked = [(self._rooms[b.room], b.minutes)
                  for b in self._bookings.values()
                  if week_of(b.start) == week]
        return [(room.name, sum(minutes for of, minutes in booked
                                if room.name in (of.name, *of.parts)))
                for room in self.rooms()]

    def minutes_of_persons(self, bookings):
        """How many minutes the persons of these bookings have booked in all."""
        # A list, not a set: a `person` need not be hashable.
        persons = [b.person for b in bookings]
        return sum(b.minutes for b in self._bookings.values()
                   if b.person in persons)
