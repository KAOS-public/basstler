"""The rooms and bookings, kept in memory."""

from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace

from errors import Refused
from messages import Mailbox
from numbered import NumberedList
from spans import Spanned
from values import (MINUTES_PER_DAY, MINUTES_PER_WEEK, is_whole_number,
                    require)
from waiting import Request, WaitingList


@dataclass(frozen=True)
class Room:
    name: str
    seats: int
    gap: int = 0  # minutes to be left free between two bookings
    parts: tuple = ()  # the names of the rooms a joined room consists of

    def is_in_way_of(self, other):
        """Whether the two rooms take up some of the same space."""
        return not self._space.isdisjoint(other._space)

    @property
    def _space(self):
        """The names of the unjoined rooms that this room takes up."""
        return set(self.parts or [self.name])

    @property
    def booked_with(self):
        """The names of the rooms that a booking of this room counts for."""
        return (self.name, *self.parts)

    def has_seats_for(self, people):
        return people <= self.seats


def in_listing_order(rooms):
    """The order of every list of rooms in an answer: most seats first, then by name."""
    return sorted(rooms, key=lambda r: (-r.seats, r.name))


@dataclass(frozen=True)
class Hours:
    """The opening hours of every day, in minutes from its beginning."""

    open: int
    close: int

    def on(self, day):
        """The opening and closing time of that day."""
        midnight = day * MINUTES_PER_DAY
        return midnight + self.open, midnight + self.close


@dataclass(frozen=True)
class Booking(Request, Spanned):
    """A request that has got its place, under its booking number."""

    number: int
    series: int | None = None  # None: booked on its own
    confirmed: bool = False

    @property
    def minutes(self):
        return self.end - self.start

    @property
    def day(self):
        """The day of the booking; it lies within one."""
        return self.start // MINUTES_PER_DAY

    @property
    def week(self):
        """The week of the booking; it lies within one day, so within one."""
        return self.start // MINUTES_PER_WEEK

    def in_place_of(self, other):
        """This booking with the room and time of the other one."""
        return replace(self, room=other.room, start=other.start,
                       end=other.end)

    def following(self, old):
        """This booking as the successor of `old`, its state until now.

        In a new room or at a new time it has to be confirmed again.
        """
        if (self.room, self.start, self.end) == (old.room, old.start, old.end):
            return self
        return replace(self, confirmed=False)


@dataclass(frozen=True)
class Block(Spanned):
    """A time in which a room is closed; it may span several days."""

    room: str
    start: int
    end: int


def overlap(span, other):
    """Whether two spans share some time; touching is not enough."""
    return span[0] < other[1] and other[0] < span[1]


def spans_left_free(blocked, opening, closing):
    """The longest spans from opening to closing that overlap no blocked one.

    The blocked spans have to be sorted by their start.
    """
    free = []
    start = opening
    # The closing time ends the last free span like a blocked span does.
    for blocked_start, blocked_end in [*blocked, (closing, closing)]:
        end = min(blocked_start, closing)
        if start < end:
            free.append((start, end))
        start = max(start, blocked_end)
    return free


class Store:
    def __init__(self):
        self._rooms = {}
        # A list of (person, minutes), as a person may not hash.
        self._quotas = []
        self._confirm_minutes = None  # None: no confirmation is needed
        self._bookings = {}
        self._last_number = 0
        self._last_series = 0
        self._hours = Hours(0, MINUTES_PER_DAY)
        self.now = 0  # the present time
        self.mailbox = Mailbox()
        self.waiting = WaitingList()
        self.blocks = NumberedList(Block, "unknown_block")

    def set_now(self, time):
        """Tell the present time, which must not lie before the one so far.

        Waiting requests that would start before it end without a message.
        Bookings not confirmed in time are cancelled.
        """
        self.now = time
        self.waiting.remove_starting_before(time)
        self._cancel_unconfirmed()

    def _cancel_unconfirmed(self):
        """Cancel the upcoming bookings whose time to confirm is over."""
        if self._confirm_minutes is None:
            return
        due_before = self.now + self._confirm_minutes
        for booking in list(self._bookings.values()):
            if (not booking.confirmed and not self._is_past(booking.start)
                    and booking.start < due_before):
                self._end(booking)

    def set_confirm(self, minutes):
        """Set how early to confirm and return the value valid until now."""
        before = self._confirm_minutes
        self._confirm_minutes = minutes
        return {"minutes": before}

    def confirm(self, number):
        booking = self._booking(number)
        self._require_not_past(booking.start)
        self._bookings[booking.number] = replace(booking, confirmed=True)

    def _is_past(self, start):
        return start < self.now

    def _require_not_past(self, *starts):
        if any(self._is_past(start) for start in starts):
            raise Refused("past")

    def set_hours(self, opening, closing):
        """Set the hours and return those valid until now."""
        before = asdict(self._hours)
        self._hours = Hours(opening, closing)
        return before

    def add_room(self, name, seats):
        self._add(Room(name, seats))

    def join_rooms(self, name, parts):
        """Add a room that consists of the rooms named by `parts`."""
        # A joined part is a bad value, which comes before an unknown room.
        require(not any(self._rooms[part].parts
                        for part in parts if part in self._rooms))
        seats = sum(self._room(part).seats for part in parts)
        self._add(Room(name, seats, parts=tuple(parts)))

    def _add(self, room):
        if room.name in self._rooms:
            raise Refused("exists")
        self._rooms[room.name] = room

    def remove_room(self, name):
        """Remove the room and every joined room it is a part of."""
        self._room(name)
        joined = [room.name for room in self._rooms.values()
                  if name in room.parts]
        for removed in [name, *joined]:
            self._remove_with_belongings(removed)

    def _remove_with_belongings(self, name):
        """Remove the room with all that belongs to it.

        Its bookings are cancelled, those of the past without a message; its
        waiting requests and blocks end.
        """
        for booking in self.bookings_in(name):
            if self._is_past(booking.start):
                del self._bookings[booking.number]
            else:
                self._end(booking)
        self.waiting.remove_room(name)
        self.blocks.remove_room(name)
        del self._rooms[name]

    def rooms(self):
        """All rooms, in listing order."""
        return in_listing_order(self._rooms.values())

    def usage(self, week):
        """Every room, in listing order, with its booked minutes of that week."""
        minutes = dict.fromkeys(self._rooms, 0)
        for booking in self._bookings.values():
            if booking.week == week:
                for name in self._rooms[booking.room].booked_with:
                    minutes[name] += booking.minutes
        return [(room.name, minutes[room.name]) for room in self.rooms()]

    def bookings_on(self, day):
        """The bookings of that day in all rooms, sorted by start.

        Those with the same start are in the listing order of their rooms.
        """
        found = [booking for room in self.rooms()
                 for booking in self.bookings_in(room.name)
                 if booking.day == day]
        # Sorting is stable, and so keeps the listing order.
        return sorted(found, key=lambda b: b.start)

    def set_gap(self, name, minutes):
        """Set the gap of the room and return the one valid until now."""
        room = self._room(name)
        self._rooms[name] = replace(room, gap=minutes)
        return {"minutes": room.gap}

    def set_quota(self, person, minutes):
        """Set the quota of the person and return the one valid until now."""
        before = self._quota(person)
        self._replace_quotas([person], person, minutes)
        return {"minutes": before}

    def _replace_quotas(self, persons, person, minutes):
        """Drop the quotas of the persons and give `person` this one."""
        others = [entry for entry in self._quotas if entry[0] not in persons]
        self._quotas = [*others, (person, minutes)]

    def _quota(self, person):
        """The minutes per week that person may book; None means any number."""
        return next((minutes for owner, minutes in self._quotas
                     if owner == person), None)

    def rename_person(self, person, name):
        """Give the person a new name; with a name in use, the two are one.

        Everything that is kept under the name of a person has to follow here.
        """
        quota = self._quota(name)
        if quota is None:
            quota = self._quota(person)
        self._replace_quotas([person, name], name, quota)
        self._bookings = {number: booking.renamed(person, name)
                          for number, booking in self._bookings.items()}
        self.waiting.rename_person(person, name)
        self.mailbox.rename_person(person, name)

    def book(self, room, start, end, person, people, series=None):
        """Book the room and return the number of the new booking."""
        number = self._last_number + 1
        self._place(Booking(room, start, end, person, people, number=number,
                            series=series))
        self._last_number = number
        return number

    def waiting_in(self, room):
        """The numbers and requests waiting for an existing room."""
        self._room(room)
        return self.waiting.in_room(room)

    def book_waiting(self):
        """Book every waiting request that the rules now allow."""
        self.waiting.book_possible(self.book)

    def block(self, room, start, end):
        """Close the room for that time and return the number of the block.

        The bookings in the way are cancelled, those of all rooms in the way
        of this one; those of the past are left as they are.
        """
        closed = self._room(room)
        self._require_not_past(start)
        number = self.blocks.add(room=room, start=start, end=end)
        for booking in self._bookings_in_the_way(closed):
            if (not self._is_past(booking.start)
                    and overlap(booking.span, (start, end))):
                self._end(booking)
        return number

    def blocks_in(self, room):
        """The numbers and blocks of an existing room, sorted by start."""
        self._room(room)
        return sorted(self.blocks.in_room(room),
                      key=lambda entry: entry[1].start)

    def book_series(self, room, start, end, person, people, every, times):
        """Book the same time `times` times, `every` that many days.

        Returns the number of the series and those of its bookings.
        """
        series = self._last_series + 1
        step = every * MINUTES_PER_DAY
        with self._all_or_nothing():
            numbers = [
                self.book(room, start + shift, end + shift, person, people,
                          series)
                for shift in range(0, times * step, step)
            ]
        self._last_series = series
        return series, numbers

    @contextmanager
    def _all_or_nothing(self):
        """Undo all bookings and their messages if one of them is refused."""
        last_number = self._last_number
        try:
            with self._bookings_restored_if_refused():
                yield
        except Refused:
            self._last_number = last_number
            self.mailbox.discard()
            raise

    @contextmanager
    def _bookings_restored_if_refused(self):
        """Undo all changes to the bookings if a refusal comes up."""
        before = self._bookings
        self._bookings = dict(before)
        try:
            yield
        except Refused:
            self._bookings = before
            raise

    def move(self, number, room, start, end):
        """Give the booking a new room and time."""
        self._room(room)  # unknown_room comes before unknown_booking
        booking = self._booking(number)
        self._place(replace(booking, room=room, start=start, end=end))

    def swap(self, first, second):
        """Let two different bookings exchange their rooms and times."""
        one, other = self._booking(first), self._booking(second)
        self._place(one.in_place_of(other), other.in_place_of(one))

    def _place(self, *bookings):
        """Put the bookings to their rooms and times, if the rules allow it.

        A booking with the same number is replaced and is no obstacle. The
        rules are checked with all of the bookings in their new places, one
        rule after the other, so that the order of errors holds for them all.
        Neither the old time of a booking nor its new one may be past.

        Every command that puts a booking to a time has to do it through here,
        which also sees to the message to its person and to whether it stays
        confirmed.

        A rule about time belongs in `_open_span` or `_blocked_spans`, so that
        `free_times` follows it too.
        """
        kinds = ["moved" if b.number in self._bookings else "booked"
                 for b in bookings]
        self._require_no_past_time(bookings)
        bookings = [b.following(self._bookings.get(b.number, b))
                    for b in bookings]
        rules = (self._require_seats, self._require_open,
                 self._require_unblocked, self._require_within_quota,
                 self._require_free)
        with self._bookings_restored_if_refused():
            self._bookings.update({b.number: b for b in bookings})
            for rule in rules:
                for booking in bookings:
                    rule(booking)
        for kind, booking in zip(kinds, bookings):
            self.mailbox.note(kind, booking)

    def _require_no_past_time(self, bookings):
        """Refuse if a new or a replaced time of the bookings is past."""
        for booking in bookings:
            self._room(booking.room)  # unknown_room comes before past
        replaced = [self._bookings[b.number] for b in bookings
                    if b.number in self._bookings]
        self._require_not_past(*(b.start for b in [*bookings, *replaced]))

    def _require_seats(self, booking):
        """Refuse if the room of the booking is too small."""
        if not self._room(booking.room).has_seats_for(booking.people):
            raise Refused("too_small")

    def _require_open(self, booking):
        """Refuse if the booking does not lie within the opening hours."""
        opening, closing = self._open_span(booking.day)
        if booking.start < opening or booking.end > closing:
            raise Refused("outside_hours")

    def _require_unblocked(self, booking):
        """Refuse if a block is in the way of the booking, gap included."""
        room = self._room(booking.room)
        if any(overlap(booking.span, blocked)
               for blocked in self._block_spans(room)):
            raise Refused("blocked")

    def _require_within_quota(self, booking):
        """Refuse if the booking takes its person over quota in its week.

        A booking with the same number is replaced and does not count.
        """
        quota = self._quota(booking.person)
        if quota is None:
            return
        others = sum(b.minutes for b in self._bookings.values()
                     if b.person == booking.person and b.week == booking.week
                     and b.number != booking.number)
        if others + booking.minutes > quota:
            raise Refused("over_quota")

    def _require_free(self, booking):
        """Refuse if a block or another booking is in the way, gap included."""
        room = self._room(booking.room)
        if any(overlap(booking.span, blocked)
               for blocked in self._blocked_spans(room, booking.number)):
            raise Refused("taken")

    def free_times(self, name, day):
        """The longest spans of that day in which the room can be booked."""
        room = self._room(name)
        return spans_left_free(self._blocked_spans(room),
                               *self._open_span(day))

    def earliest_free(self, people, minutes, day):
        """The room and start of the earliest time on that day to book.

        Of several rooms free at that time, it is the first in listing order.
        """
        starts = [(room.name, self._earliest_start(room.name, minutes, day))
                  for room in self.rooms() if room.has_seats_for(people)]
        found = [(name, start) for name, start in starts if start is not None]
        if not found:
            raise Refused("nothing_free")
        # `min` keeps the first of equals, and so the listing order.
        return min(found, key=lambda entry: entry[1])

    def _earliest_start(self, name, minutes, day):
        """When the room is first free that long on that day, or None."""
        return next((start for start, end in self.free_times(name, day)
                     if end - start >= minutes), None)

    def _open_span(self, day):
        """The span of that day within which bookings have to lie.

        It does not begin before now; on a past day it begins after its end.
        """
        opening, closing = self._hours.on(day)
        return max(opening, self.now), closing

    def _blocked_spans(self, room, ignored_number=None):
        """The spans no booking may overlap, sorted by start.

        These are the spans of the blocks and bookings of all rooms in the way
        of this one, the gap included.
        """
        booked = [b.blocked_span(self._gap_between(room, b.room))
                  for b in self._bookings_in_the_way(room)
                  if b.number != ignored_number]
        return sorted(booked + self._block_spans(room))

    def _block_spans(self, room):
        """The spans no booking may overlap because of blocks, gap included."""
        return [block.blocked_span(self._gap_between(room, name))
                for name in self._names_in_the_way(room)
                for _, block in self.blocks.in_room(name)]

    def _gap_between(self, room, other_name):
        """The minutes to be left free between the two: the larger gap."""
        return max(room.gap, self._rooms[other_name].gap)

    def _bookings_in_the_way(self, room):
        names = self._names_in_the_way(room)
        return [b for b in self._bookings.values() if b.room in names]

    def _names_in_the_way(self, room):
        """The names of the rooms in the way of this one, itself included."""
        return {other.name for other in self._rooms.values()
                if room.is_in_way_of(other)}

    def _room(self, name):
        if name not in self._rooms:
            raise Refused("unknown_room")
        return self._rooms[name]

    def _booking(self, number):
        # Only a whole number can name a booking; other values may not even
        # hash, and true would be taken for 1.
        if not is_whole_number(number) or number not in self._bookings:
            raise Refused("unknown_booking")
        return self._bookings[number]

    def cancel(self, number):
        self._end(self._booking(number))

    def cancel_series(self, series):
        """Cancel what is left of the series and return how many that were.

        Its bookings of the past are left as they are and not counted.
        """
        bookings = self._upcoming_of_series(series)
        for booking in bookings:
            self._end(booking)
        return len(bookings)

    def _upcoming_of_series(self, series):
        """The bookings of the series not yet past; there is at least one."""
        # None and true must not name a series.
        found = [b for b in self._bookings.values()
                 if is_whole_number(series) and b.series == series
                 and not self._is_past(b.start)]
        if not found:
            raise Refused("unknown_series")
        return found

    def _end(self, booking):
        """Remove the booking and see to the message to its person.

        Every command that ends a booking has to do it through here, which
        refuses to cancel a past one.
        """
        self._require_not_past(booking.start)
        del self._bookings[booking.number]
        self.mailbox.note("cancelled", booking)

    def minutes_of_persons(self, numbers):
        """The minutes booked altogether by the persons of these bookings."""
        # A list, as a person may be a value that does not hash.
        persons = [self._booking(number).person for number in numbers]
        return sum(b.minutes for b in self._bookings.values()
                   if b.person in persons)

    def bookings_in(self, room):
        """The bookings of an existing room, sorted by start."""
        self._room(room)
        found = [b for b in self._bookings.values() if b.room == room]
        return sorted(found, key=lambda b: b.start)
