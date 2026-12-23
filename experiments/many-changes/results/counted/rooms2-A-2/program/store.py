"""The rooms and bookings, kept in memory."""

from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import NamedTuple

from errors import Refused

MINUTES_PER_DAY = 24 * 60
MINUTES_PER_WEEK = 7 * MINUTES_PER_DAY


class Stretch(NamedTuple):
    """A time from `start` to `end`, in minutes from the beginning of day 0."""

    start: int
    end: int

    def contains(self, other):
        return self.start <= other.start and other.end <= self.end

    def overlaps(self, other):
        return self.start < other.end and other.start < self.end


def stretches_between(window, blocked):
    """Return the parts of `window` outside all `blocked` stretches.

    The parts are as long as possible and the earliest comes first.
    """
    found = []
    start = window.start
    for block in sorted(blocked):
        found.append(Stretch(start, min(block.start, window.end)))
        start = max(start, block.end)
    found.append(Stretch(start, window.end))
    return [s for s in found if s.start < s.end]


@dataclass(frozen=True)
class Hours:
    """Opening hours of every day, in minutes from the beginning of the day."""

    open: int = 0
    close: int = MINUTES_PER_DAY

    def on(self, day):
        """Return the time from opening to closing on a day."""
        day_start = day * MINUTES_PER_DAY
        return Stretch(day_start + self.open, day_start + self.close)


@dataclass(frozen=True)
class Room:
    name: str
    seats: int
    gap: int = 0  # minutes to leave free between two bookings
    parts: frozenset = frozenset()  # names of the rooms a joined room is of

    @property
    def space(self):
        """Return the names of the rooms whose floor this room takes up."""
        return self.parts or {self.name}

    def in_way_of(self, other):
        """Tell whether using one of the two rooms uses some of the other."""
        return not self.space.isdisjoint(other.space)

    def counts_for(self, name):
        """Tell whether a booking of this room is use of the room `name`."""
        return name == self.name or name in self.parts


def largest_first(rooms):
    """Return rooms in the order that every list of rooms in an answer has."""
    return sorted(rooms, key=lambda r: (-r.seats, r.name))


@dataclass(frozen=True)
class Entry:
    """What takes up the time of a room: a booking or a block."""

    number: int
    room: str
    start: int
    end: int

    @property
    def time(self):
        return Stretch(self.start, self.end)

    def kept_free(self, gap):
        """Return the time it keeps others out of, with `gap` on both sides."""
        return Stretch(self.start - gap, self.end + gap)


@dataclass(frozen=True)
class Booking(Entry):
    person: str
    people: int

    @property
    def minutes(self):
        return self.end - self.start

    @property
    def day(self):
        return self.start // MINUTES_PER_DAY

    @property
    def week(self):
        return self.start // MINUTES_PER_WEEK

    def in_place_of(self, other):
        """Return this booking with the room and time of the other one."""
        return replace(
            self, room=other.room, start=other.start, end=other.end
        )


@dataclass(frozen=True)
class Block(Entry):
    """A time during which a room is closed, for repairs."""


def message_about(before, after):
    """Return the message on how a booking got from `before` to `after`.

    Either is None if the booking did not exist then.
    """
    booking = after or before
    if before is None:
        kind = "booked"
    elif after is None:
        kind = "cancelled"
    else:
        kind = "moved"
    return {
        "kind": kind,
        "booking": booking.number,
        "room": booking.room,
        "start": booking.start,
        "end": booking.end,
    }


def without_room(table, room):
    """Return the entries of `table` that are not of the room."""
    return {n: entry for n, entry in table.items() if entry.room != room}


def renamed(booking, old, new):
    """Return the booking as it is after the person `old` is renamed `new`."""
    return replace(booking, person=new) if booking.person == old else booking


def numbered(table, number, code):
    """Return the entry of `table` under `number`, or refuse with `code`."""
    # Compared one by one: a number of any JSON type is then just unknown.
    # JSON true is not the number 1, although Python holds them equal.
    if isinstance(number, bool) or number not in list(table):
        raise Refused(code)
    return table[number]


class Store:
    def __init__(self):
        self.now = 0  # the present time, which never goes back
        self._rooms = {}
        self._bookings = {}
        self._last_number = 0
        # The booking numbers of each series, by the number of the series.
        self._series = {}
        # Waiting requests by their number, in the order of the numbers. Each
        # is held as the Booking it asks for, with its waiting number.
        self._waiting = {}
        self._last_waiting = 0
        # The blocks by their number, in that order. Ended ones are kept, as
        # bookings have to keep their gap from them too.
        self._blocks = {}
        self._last_block = 0
        self._hours = Hours()
        # The bookings as they were when confirmed, by their number.
        self._confirmed = {}
        # How many minutes before its start a booking has to be confirmed,
        # None if no confirmation is needed.
        self._confirm_minutes = None
        # Pairs of person and minutes a week, only for those with a limit.
        self._quotas = []
        # Pairs of person and message, the oldest first.
        self._messages = []
        # The bookings that messages compare with, as they were before.
        self._before = {}

    @contextmanager
    def sending_messages(self):
        """Send messages on all that happens to bookings within this context.

        Every command runs within it, so no command sends messages itself.
        """
        self._before = dict(self._bookings)
        try:
            yield
        finally:
            self._send_messages(self._before)

    @property
    def today(self):
        return self.now // MINUTES_PER_DAY

    @property
    def this_week(self):
        return self.now // MINUTES_PER_WEEK

    def set_now(self, time):
        """Move the present time on to `time`, which is not before it.

        Waiting requests whose start has passed by then are dropped. Bookings
        not confirmed in time are cancelled.
        """
        self.now = time
        self._waiting = {
            n: w for n, w in self._waiting.items() if not self._has_started(w)
        }
        self._cancel_unconfirmed()

    def set_confirm(self, minutes):
        """Set the time to confirm in and return the one valid until now."""
        before, self._confirm_minutes = self._confirm_minutes, minutes
        return before

    def confirm(self, number):
        booking = self._require_booking(number)
        self._require_not_past(booking)
        # Kept apart from the booking: replacing it would send a message.
        self._confirmed[booking.number] = booking

    def is_confirmed(self, booking):
        """Tell whether a booking is confirmed as it now is.

        One that was given a place and time again is a new object, so it has
        to be confirmed again.
        """
        return self._confirmed.get(booking.number) is booking

    def _cancel_unconfirmed(self):
        """Cancel the bookings for which the time to confirm has run out."""
        if self._confirm_minutes is None:
            return
        deadline = self.now + self._confirm_minutes
        self._cancel_unstarted(
            lambda b: b.start < deadline and not self.is_confirmed(b)
        )

    def _cancel_unstarted(self, is_hit):
        """Cancel each booking that `is_hit` picks and has not started."""
        for booking in list(self._bookings.values()):
            if is_hit(booking) and not self._has_started(booking):
                self.cancel(booking.number)

    def _has_started(self, entry):
        """Tell whether a booking or request started before the present."""
        return entry.start < self.now

    def _require_not_past(self, entry):
        """Refuse to put or change what starts before the present time."""
        if self._has_started(entry):
            raise Refused("past")

    def _send_messages(self, before):
        """Send one message per booking that differs from how it was `before`.

        A booking is never altered but replaced, so a new object tells that
        something happened to it, even if it got the same room and time again.
        Nothing is sent if a booking that had already started is gone.
        """
        for number in sorted(before.keys() | self._bookings.keys()):
            old, new = before.get(number), self._bookings.get(number)
            gone_after_start = new is None and self._has_started(old)
            if old is not new and not gone_after_start:
                person = (new or old).person
                self._messages.append((person, message_about(old, new)))

    def messages_to(self, person):
        """Return the messages sent to a person, the oldest first."""
        # Compared one by one: a person may be of any JSON type.
        return [message for to, message in self._messages if to == person]

    def set_hours(self, hours):
        """Set the opening hours and return those valid until now."""
        before, self._hours = self._hours, hours
        return before

    def set_gap(self, room, gap):
        """Set the gap of a room and return the one valid until now."""
        self.require_room(room)
        before = self._rooms[room].gap
        self._rooms[room] = replace(self._rooms[room], gap=gap)
        return before

    def quota_of(self, person):
        """Return the minutes a week a person may book, None if unlimited."""
        # Compared one by one: a person may be of any JSON type.
        return next((m for who, m in self._quotas if who == person), None)

    def set_quota(self, person, minutes):
        """Set the quota of a person and return the one valid until now."""
        before = self.quota_of(person)
        self._quotas = [q for q in self._quotas if q[0] != person]
        if minutes is not None:
            self._quotas.append((person, minutes))
        return before

    def rename_person(self, old, new):
        """Give the person `old` the name `new`, without sending a message.

        If `new` is a person already, the two become one, who keeps the quota
        of `new`, or that of `old` if `new` has none.
        """
        quota = self.quota_of(new)
        if quota is None:
            quota = self.quota_of(old)
        self.set_quota(old, None)
        self.set_quota(new, quota)
        # One list for all persons, so merged messages stay in sending order.
        self._messages = [
            (new if to == old else to, message)
            for to, message in self._messages
        ]
        self._waiting = {
            n: renamed(w, old, new) for n, w in self._waiting.items()
        }
        for booking in list(self._bookings.values()):
            self._replace_unnoticed(booking, renamed(booking, old, new))

    def _replace_unnoticed(self, booking, after):
        """Put `after` where `booking` is, as if it had always been there.

        So no message is sent on it, and it stays confirmed if it was.
        """
        for table in (self._bookings, self._before, self._confirmed):
            if table.get(booking.number) is booking:
                table[booking.number] = after

    def require_room(self, room):
        if room not in self._rooms:
            raise Refused("unknown_room")

    def add_room(self, name, seats):
        self._add(Room(name, seats))

    def join_rooms(self, name, parts):
        """Add a room that consists of the rooms named in the set `parts`."""
        if any(r.parts for r in self._rooms.values() if r.name in parts):
            raise Refused("bad_value")
        for part in parts:
            self.require_room(part)
        seats = sum(self._rooms[part].seats for part in parts)
        self._add(Room(name, seats, parts=parts))

    def _add(self, room):
        if room.name in self._rooms:
            raise Refused("exists")
        self._rooms[room.name] = room

    def remove_room(self, name):
        """Remove a room and every joined room that it is a part of."""
        self.require_room(name)
        joined = [r.name for r in self._rooms.values() if name in r.parts]
        for each in [name, *joined]:
            self._remove_alone(each)

    def _remove_alone(self, name):
        """Remove one room and all that belongs to it.

        Its bookings are cancelled, its waiting requests and blocks end.
        Bookings that have started are removed too.
        """
        self._bookings = without_room(self._bookings, name)
        self._waiting = without_room(self._waiting, name)
        self._blocks = without_room(self._blocks, name)
        del self._rooms[name]

    def rooms(self):
        """Return all rooms, the largest first."""
        return largest_first(self._rooms.values())

    def usage(self, week):
        """Return each room with the minutes it is booked in a week.

        The rooms are in the order of rooms.
        """
        booked = [b for b in self._bookings.values() if b.week == week]
        return [(room, self._minutes_of_room(room, booked))
                for room in self.rooms()]

    def _minutes_of_room(self, room, bookings):
        """Return how many minutes of these bookings are use of a room."""
        return sum(
            b.minutes for b in bookings
            if self._rooms[b.room].counts_for(room.name)
        )

    def bookings_in(self, room):
        """Return the bookings of a room, the earliest start first."""
        self.require_room(room)
        found = [b for b in self._bookings.values() if b.room == room]
        return sorted(found, key=lambda b: b.start)

    def bookings_on(self, day):
        """Return the bookings of a day in all rooms, the earliest start first.

        Those with the same start are in the order of rooms.
        """
        found = [
            b for room in self.rooms() for b in self.bookings_in(room.name)
            if b.day == day
        ]
        # The sort is stable, so the order of rooms stays for equal starts.
        return sorted(found, key=lambda b: b.start)

    def _rooms_in_way(self, room):
        """Return by name the rooms in the way of a room, itself included."""
        self.require_room(room)
        wanted = self._rooms[room]
        return {n: r for n, r in self._rooms.items() if r.in_way_of(wanted)}

    def _times_kept_free(self, room, entries):
        """Return the times that `entries` keep a room from being booked.

        The entries are bookings or blocks, of any rooms. Each one in the way
        of the room counts, with the larger gap of the two rooms around it.
        """
        in_way = self._rooms_in_way(room)
        gap = self._rooms[room].gap
        return [
            e.kept_free(max(gap, in_way[e.room].gap))
            for e in entries if e.room in in_way
        ]

    def free_stretches(self, room, day, bookings=None):
        """Return when a room can be booked on a day, the earliest first.

        Every rule about when a room can be booked, whoever books it, has to
        take effect here, as this also decides which bookings are accepted.
        Only `bookings` are in the way, if given, instead of all there are.
        """
        if bookings is None:
            bookings = self._bookings.values()
        blocked = self._times_kept_free(room, bookings)
        blocked += self._times_kept_free(room, self._blocks.values())
        blocked.append(Stretch(0, self.now))  # the past cannot be booked
        return stretches_between(self._hours.on(day), blocked)

    def earliest_free(self, people, minutes, day):
        """Return the name of a room and the earliest start it can be booked.

        The room has seats for `people` and can be booked for `minutes` from
        then on, that day. Of several rooms, the first in the order of rooms.
        """
        found = [
            (room.name, stretch.start)
            for room in self.rooms() if room.seats >= people
            for stretch in self.free_stretches(room.name, day)
            if stretch.end - stretch.start >= minutes
        ]
        if not found:
            raise Refused("nothing_free")
        # Of equal starts, min keeps the first, so the order of rooms decides.
        return min(found, key=lambda place: place[1])

    def block(self, room, start, end):
        """Close a room for a time and return the number of the block.

        All bookings that overlap this time are cancelled, in the room and in
        every room in its way. Those that have started stay as they are.
        """
        in_way = self._rooms_in_way(room)
        block = Block(self._last_block + 1, room, start, end)
        self._require_not_past(block)
        self._last_block = block.number
        self._blocks[block.number] = block
        self._cancel_unstarted(
            lambda b: b.room in in_way and b.time.overlaps(block.time)
        )
        return block.number

    def unblock(self, number):
        wanted = numbered(self._standing_blocks(), number, "unknown_block")
        del self._blocks[wanted.number]

    def blocks_in(self, room):
        """Return the blocks of a room that have not ended, by number."""
        self.require_room(room)
        return [b for b in self._standing_blocks().values() if b.room == room]

    def _standing_blocks(self):
        """Return the blocks that have not ended, by their number."""
        return {n: b for n, b in self._blocks.items() if b.end > self.now}

    def book(self, room, start, end, person, people):
        """Book a room and return the new booking."""
        booking = Booking(
            self._last_number + 1, room, start, end, person, people
        )
        self._require_places([booking])
        self._last_number = booking.number
        self._bookings[booking.number] = booking
        return booking

    def book_series(self, room, stretches, person, people):
        """Book a room for each of the `stretches`, in the order given.

        Return the number of the new series and its bookings. If one of them
        is refused, nothing is booked and no number is used up.
        """
        before = dict(self._bookings), self._last_number
        try:
            booked = [
                self.book(room, start, end, person, people)
                for start, end in stretches
            ]
        except Refused:
            self._bookings, self._last_number = before
            raise
        series = len(self._series) + 1
        self._series[series] = [b.number for b in booked]
        return series, booked

    def add_waiting(self, room, start, end, person, people):
        """Keep a booking waiting and return the number of the request."""
        self._last_waiting += 1
        self._waiting[self._last_waiting] = Booking(
            self._last_waiting, room, start, end, person, people
        )
        return self._last_waiting

    def waiting_in(self, room):
        """Return the waiting requests of a room, in the order of numbers."""
        self.require_room(room)
        return [w for w in self._waiting.values() if w.room == room]

    def cancel_waiting(self, number):
        wanted = numbered(self._waiting, number, "unknown_waiting")
        del self._waiting[wanted.number]

    def book_waiting(self):
        """Try each waiting request once and book those that now can be."""
        for wanted in list(self._waiting.values()):
            try:
                self.book(
                    wanted.room, wanted.start, wanted.end,
                    wanted.person, wanted.people,
                )
            except Refused:
                continue
            del self._waiting[wanted.number]

    def cancel_series(self, series):
        """Cancel what is left of a series and return how many that were.

        Bookings that have started are not counted as left.
        """
        members = numbered(self._series, series, "unknown_series")
        left = [
            number for number in members
            if number in self._bookings
            and not self._has_started(self._bookings[number])
        ]
        if not left:
            raise Refused("unknown_series")
        for number in left:
            self.cancel(number)
        return len(left)

    def move(self, number, room, start, end):
        """Give a booking a new room and time and return it as it then is."""
        self.require_room(room)
        booking = self._require_booking(number)
        moved = replace(booking, room=room, start=start, end=end)
        self._put_anew([booking], [moved])
        return moved

    def swap(self, first, second):
        """Let two bookings exchange their rooms and times.

        Return both as they then are.
        """
        one = self._require_booking(first)
        other = self._require_booking(second)
        swapped = [one.in_place_of(other), other.in_place_of(one)]
        self._put_anew([one, other], swapped)
        return swapped

    def _put_anew(self, old, new):
        """Replace the bookings `old` by `new`, if all of those may be."""
        for booking in old:
            self._require_not_past(booking)
        self._require_places(new, moved=old)
        for booking in new:
            self._bookings[booking.number] = booking

    def minutes_of_persons(self, bookings):
        """Return the minutes booked by all who hold one of these bookings."""
        # A list, not a set: a person may be of any JSON type.
        persons = [b.person for b in bookings]
        return sum(b.minutes for b in self._bookings.values()
                   if b.person in persons)

    def _require_places(self, places, moved=()):
        """Refuse bookings that may not all be put where they are.

        Every way of putting a booking to a time has to pass this check.
        The `moved` bookings, as they were until now, are no obstacle, but
        each of the `places` is one for the others.
        """
        staying = [b for b in self._bookings.values() if b not in moved]
        # One rule after the other, each for all places: the first error
        # that applies to any of them wins.
        for require in (
            self._require_known_room,
            self._require_future,
            self._require_seats,
            self._require_hours,
            self._require_unblocked,
            self._require_quota,
            self._require_free,
        ):
            for place in places:
                others = staying + [p for p in places if p is not place]
                require(place, others)

    def _require_known_room(self, booking, others):
        self.require_room(booking.room)

    def _require_future(self, booking, others):
        self._require_not_past(booking)

    def _require_seats(self, booking, others):
        """Refuse a booking of a room that is too small for it."""
        if booking.people > self._rooms[booking.room].seats:
            raise Refused("too_small")

    def _require_hours(self, booking, others):
        """Refuse a booking that is not within the hours of one day."""
        # Hours end with their day at the latest, so this keeps to one day.
        if not self._hours.on(booking.day).contains(booking.time):
            raise Refused("outside_hours")

    def _require_unblocked(self, booking, others):
        """Refuse a booking that a block or the gap around it is in the way of."""
        closed = self._times_kept_free(booking.room, self._blocks.values())
        if any(time.overlaps(booking.time) for time in closed):
            raise Refused("blocked")

    def _require_quota(self, booking, others):
        """Refuse a booking that takes its person over the quota of a week."""
        quota = self.quota_of(booking.person)
        if quota is None:
            return
        booked = sum(
            b.minutes for b in others
            if b.person == booking.person and b.week == booking.week
        )
        if booked + booking.minutes > quota:
            raise Refused("over_quota")

    def _require_free(self, booking, others):
        """Refuse a booking that other bookings leave no room for."""
        free = self.free_stretches(booking.room, booking.day, others)
        if not any(stretch.contains(booking.time) for stretch in free):
            raise Refused("taken")

    def _require_booking(self, number):
        return numbered(self._bookings, number, "unknown_booking")

    def cancel(self, number):
        booking = self._require_booking(number)
        self._require_not_past(booking)
        del self._bookings[booking.number]
