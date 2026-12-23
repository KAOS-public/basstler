"""Rooms and bookings, kept in memory."""
from collections import Counter
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from operator import itemgetter

from claim import Block, Claim
from errors import Refused
from mailbox import Mailbox
from register import Register
from spans import overlap, uncovered
from values import MINUTES_PER_DAY, day_number, require, week_number


@dataclass(frozen=True)
class Room:
    name: str
    seats: int
    gap: int = 0
    # The names of the rooms it consists of; empty unless it is a joined room.
    parts: frozenset = frozenset()

    @property
    def joined(self):
        return bool(self.parts)

    @property
    def footprint(self):
        """The names of the unjoined rooms that using this room uses."""
        return self.parts or frozenset({self.name})

    def in_the_way_of(self, other):
        return not self.footprint.isdisjoint(other.footprint)

    def seats_enough(self, people):
        return people <= self.seats


@dataclass(frozen=True)
class Booking(Claim):
    # The number of the series it was booked in, if any.
    series: int | None = None
    # Whether it was confirmed since it got its room and time.
    confirmed: bool = False

    @property
    def place(self):
        return self.room, self.start, self.end

    @property
    def minutes(self):
        return self.end - self.start


@dataclass(frozen=True)
class Hours:
    """The opening hours of every day, in minutes from its beginning."""
    open: int
    close: int

    def span_on(self, day):
        """The span of the opening hours on that day."""
        midnight = day * MINUTES_PER_DAY
        return midnight + self.open, midnight + self.close

    def contain(self, start, end):
        """Whether the span lies within one day and its opening hours."""
        opening, closing = self.span_on(day_number(start))
        return opening <= start and end <= closing


def _at_place_of(booking, other):
    """The booking with the room and time of the other one."""
    return replace(booking, room=other.room, start=other.start, end=other.end)


class Store:
    def __init__(self):
        self._rooms = {}
        # The weekly limit of minutes, by person; without an entry, none.
        self._quotas = {}
        self._bookings = {}
        self._last_number = 0
        self._last_series = 0
        self.mailbox = Mailbox()
        self.waitlist = Register(Claim, "unknown_waiting")
        self.blocklist = Register(Block, "unknown_block")
        self._hours = Hours(0, MINUTES_PER_DAY)
        # How many minutes before its start a booking must be confirmed;
        # None: no confirmation is needed.
        self._confirm_minutes = None
        # The present time; it never goes back.
        self.now = 0

    def advance_to(self, time):
        """Sets the present time, which must not be earlier than the last.

        Waiting requests whose start is then past end, and bookings that are
        not confirmed in time are cancelled.
        """
        self.now = time
        for request in self.waitlist.entries():
            if self._has_started(request.start):
                self.waitlist.end(request.number)
        self._cancel_unconfirmed()

    def _cancel_unconfirmed(self):
        """Cancels the bookings whose time to be confirmed has run out."""
        if self._confirm_minutes is None:
            return
        deadline = self.now + self._confirm_minutes
        # A copy: ending a booking changes the dict.
        for booking in list(self._bookings.values()):
            if (not booking.confirmed and booking.start < deadline
                    and not self._has_started(booking.start)):
                self._end(booking)

    def _has_started(self, start):
        """Whether a time beginning at `start` began before now."""
        return start < self.now

    def require_not_past(self, start):
        if self._has_started(start):
            raise Refused("past")

    def set_hours(self, hours):
        """Sets the opening hours and returns those valid until now."""
        before, self._hours = self._hours, hours
        return before

    def set_confirm(self, minutes):
        """Sets the time to confirm in and returns the one valid until now."""
        before, self._confirm_minutes = self._confirm_minutes, minutes
        return before

    def set_quota(self, person, minutes):
        """Sets a person's quota and returns the one valid until now."""
        before = self._quotas.get(person)
        self._quotas[person] = minutes
        return before

    def rename_person(self, old, new):
        """Gives a person a new name in all that is kept, without a message.

        If the new name is in use, the two persons become one.
        """
        # Not through _put: the places stay and no message is sent.
        self._bookings = {
            n: b.renamed(old, new) for n, b in self._bookings.items()}
        self.waitlist.change_each(lambda request: request.renamed(old, new))
        self.mailbox.rename_person(old, new)
        self._rename_quota(old, new)

    def _rename_quota(self, old, new):
        """The quota of `new` stays; only without one does that of `old` count."""
        quota = self._quotas.pop(old, None)
        if self._quotas.get(new) is None:
            self._quotas[new] = quota

    def require_within_quota(self, booking, after):
        """`after` holds all bookings as they would be, this one among them."""
        quota = self._quotas.get(booking.person)
        if quota is None:
            return
        week = week_number(booking.start)
        booked = sum(
            b.minutes for b in after
            if b.person == booking.person and week_number(b.start) == week
        )
        if booked > quota:
            raise Refused("over_quota")

    def add_room(self, name, seats):
        self._keep_new(Room(name, seats))

    def join_rooms(self, name, parts):
        """Adds the room that consists of the rooms named in `parts`."""
        require(not any(
            self._rooms[p].joined for p in parts if p in self._rooms))
        for part in parts:
            self.require_room(part)
        seats = sum(self._rooms[part].seats for part in parts)
        self._keep_new(Room(name, seats, parts=parts))

    def _keep_new(self, room):
        if room.name in self._rooms:
            raise Refused("exists")
        self._rooms[room.name] = room

    def remove_room(self, name):
        """Removes the room and every joined room it is a part of."""
        self.require_room(name)
        joined = [r.name for r in self._rooms.values() if name in r.parts]
        for removed in [name, *joined]:
            self._remove_with_contents(removed)

    def _remove_with_contents(self, name):
        """Removes the one room and all that is kept for it."""
        for booking in self.bookings_in(name):
            # What has started goes without a message.
            if self._has_started(booking.start):
                self._forget(booking)
            else:
                self._end(booking)
        self.waitlist.end_in_room(name)
        self.blocklist.end_in_room(name)
        del self._rooms[name]

    def require_room(self, name):
        if name not in self._rooms:
            raise Refused("unknown_room")

    def set_gap(self, name, minutes):
        """Sets the gap of a room and returns the one valid until now."""
        self.require_room(name)
        room = self._rooms[name]
        self._rooms[name] = replace(room, gap=minutes)
        return room.gap

    def _names_in_the_way(self, name):
        """Names of the rooms in the way of an existing room, its own too."""
        room = self._rooms[name]
        return {r.name for r in self._rooms.values() if r.in_the_way_of(room)}

    def rooms(self):
        """All rooms in the order of every list of rooms."""
        return sorted(self._rooms.values(), key=lambda r: (-r.seats, r.name))

    def usage(self, week):
        """Each room with its booked minutes of the week, in list order.

        A booking of a joined room also counts for each of its parts.
        """
        minutes = Counter()
        for booking in self._bookings.values():
            if week_number(booking.start) == week:
                for name in {booking.room} | self._rooms[booking.room].parts:
                    minutes[name] += booking.minutes
        return [(room.name, minutes[room.name]) for room in self.rooms()]

    def require_upcoming(self, booking, after):
        self.require_not_past(booking.start)

    def require_seats(self, booking, after):
        if not self._rooms[booking.room].seats_enough(booking.people):
            raise Refused("too_small")

    def require_open(self, booking, after):
        if not self._hours.contain(booking.start, booking.end):
            raise Refused("outside_hours")

    def require_free(self, booking, after):
        """`after` holds all bookings as they would be, this one among them."""
        others = [b for b in after if b.number != booking.number]
        taken = self.denied_spans(booking.room, others)
        if any(overlap(span, booking.span) for span in taken):
            raise Refused("taken")

    def denied_spans(self, room, claims):
        """The times of an existing room denied by these bookings or blocks.

        Each with the gap that a booking of the room must keep from it.
        """
        names = self._names_in_the_way(room)
        gap = self._rooms[room].gap
        return [
            c.denied_span(max(gap, self._rooms[c.room].gap))
            for c in claims if c.room in names
        ]

    def require_unblocked(self, booking, after):
        spans = self.block_spans(booking.room)
        if any(overlap(span, booking.span) for span in spans):
            raise Refused("blocked")

    def block_spans(self, room):
        """The times of an existing room that blocks deny to bookings."""
        return self.denied_spans(room, self.blocklist.entries())

    def free_spans(self, room, day):
        """The longest spans of the day in which any booking is accepted.

        Rules about people aside, this must agree with require_bookable.
        """
        self.require_room(room)
        taken = self.denied_spans(room, self._bookings.values())
        past = (0, self.now)
        denied = [past, *taken, *self.block_spans(room)]
        return uncovered(self._hours.span_on(day), denied)

    def earliest_free(self, people, minutes, day):
        """The room and start of the earliest booking possible on that day.

        Of several rooms free at that time, the first in the list of rooms.
        """
        fits = (
            (room.name, start)
            for room in self.rooms() if room.seats_enough(people)
            for start, end in self.free_spans(room.name, day)
            if end - start >= minutes
        )
        # Of equal starts, min keeps the first: that of the earlier room.
        found = min(fits, key=itemgetter(1), default=None)
        if found is None:
            raise Refused("nothing_free")
        return found

    def require_bookable(self, *placed):
        """All that must hold before bookings are put to rooms and times.

        `placed` are the bookings as they would be, all at once. Each rule is
        checked for all of them before the next: that keeps the error order.
        """
        # unknown_room comes before every rule, and `book` has not looked yet.
        for booking in placed:
            self.require_room(booking.room)
        replaced = {booking.number: booking for booking in placed}
        after = {**self._bookings, **replaced}.values()
        rules = (
            self.require_upcoming,
            self.require_seats,
            self.require_open,
            self.require_unblocked,
            self.require_within_quota,
            self.require_free,
        )
        for rule in rules:
            for booking in placed:
                rule(booking, after)

    def book(self, room, start, end, person, people, series=None):
        number = self._last_number + 1
        booking = Booking(number, room, start, end, person, people, series)
        self.require_bookable(booking)
        self._last_number = number
        self._put("booked", booking)
        return booking

    def book_waiting(self):
        """Tries each waiting request once, in the order of their numbers."""
        for request in self.waitlist.entries():
            with suppress(Refused):
                self.book(
                    request.room, request.start, request.end,
                    request.person, request.people)
                self.waitlist.end(request.number)

    def waiting_for(self, room):
        self.require_room(room)
        return self.waitlist.in_room(room)

    def block(self, room, start, end):
        """Closes the room for the time and returns the number of the block.

        The overlapping bookings of all rooms in its way are cancelled,
        except those that have started.
        """
        self.require_room(room)
        self.require_not_past(start)
        number = self.blocklist.add(room, start, end)
        names = self._names_in_the_way(room)
        # A copy: ending a booking changes the dict.
        for booking in list(self._bookings.values()):
            if (booking.room in names and overlap(booking.span, (start, end))
                    and not self._has_started(booking.start)):
                self._end(booking)
        return number

    def blocks_in(self, room):
        self.require_room(room)
        return self.blocklist.in_room(room)

    def book_series(self, room, spans, person, people):
        """Books all the spans or none; returns the series and its bookings."""
        series = self._last_series + 1
        with self._all_or_nothing():
            made = [
                self.book(room, start, end, person, people, series)
                for start, end in spans
            ]
        self._last_series = series
        return series, made

    @contextmanager
    def _all_or_nothing(self):
        """Undoes all bookings and messages of the command if it is refused."""
        bookings, last_number = dict(self._bookings), self._last_number
        try:
            yield
        except Refused:
            self._bookings, self._last_number = bookings, last_number
            self.mailbox.discard()
            raise

    def move(self, number, room, start, end):
        self.require_room(room)
        old = self.booking(number)
        self.require_not_past(old.start)
        moved = replace(old, room=room, start=start, end=end)
        self.require_bookable(moved)
        self._put("moved", moved)
        return moved

    def swap(self, first, second):
        """Exchanges rooms and times of two different bookings; returns both."""
        one, other = self.booking(first), self.booking(second)
        # A started booking needs no check of its own: its time goes to the
        # other one, which require_bookable refuses as past.
        swapped = [_at_place_of(one, other), _at_place_of(other, one)]
        self.require_bookable(*swapped)
        for booking in swapped:
            self._put("moved", booking)
        return swapped

    def _put(self, kind, booking):
        """The only way a booking gets a place and time.

        With a new one, it must be confirmed again.
        """
        old = self._bookings.get(booking.number)
        if old is not None and old.place != booking.place:
            booking = replace(booking, confirmed=False)
        self._bookings[booking.number] = booking
        self.mailbox.note(kind, booking)

    def booking(self, number):
        # The type check keeps lists and objects away from the dict lookup.
        if not isinstance(number, int) or number not in self._bookings:
            raise Refused("unknown_booking")
        return self._bookings[number]

    def confirm(self, number):
        booking = self.booking(number)
        self.require_not_past(booking.start)
        # Not through _put: the place stays and no message is sent.
        self._bookings[number] = replace(booking, confirmed=True)

    def cancel(self, number):
        booking = self.booking(number)
        self.require_not_past(booking.start)
        self._end(booking)

    def cancel_series(self, series):
        """Cancels what is left of the series and returns how many that were.

        Bookings that have started stay and are not counted as left.
        """
        left = self._upcoming_of_series(series)
        for booking in left:
            self._end(booking)
        return len(left)

    def _upcoming_of_series(self, series):
        # The type check keeps null from matching bookings without a series.
        found = [
            b for b in self._bookings.values()
            if isinstance(series, int) and b.series == series
            and not self._has_started(b.start)
        ]
        if not found:
            raise Refused("unknown_series")
        return found

    def _end(self, booking):
        """The only way a booking ends."""
        self._forget(booking)
        self.mailbox.note("cancelled", booking)

    def _forget(self, booking):
        del self._bookings[booking.number]

    def minutes_booked_by(self, persons):
        """The minutes of all bookings of any of these persons."""
        return sum(
            b.minutes for b in self._bookings.values() if b.person in persons)

    def bookings_in(self, room):
        self.require_room(room)
        return [b for b in self._bookings.values() if b.room == room]
