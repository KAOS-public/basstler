"""The rooms and bookings, kept in memory."""

from blocks import BlockList
from booking import Booking, WaitingList, rename_in
from errors import ERROR_ORDER, Refused
from hours import ALL_DAY, day_of, week_of
from messages import Outbox
from rooms import Room
from spans import Span, subtract


def _put_in_place_of(booking, other):
    """Return the booking with the room and time of the other."""
    return booking._replace(room=other.room, start=other.start, end=other.end)


def in_week(bookings, week):
    """Return those of `bookings` that are in this week."""
    return [booking for booking in bookings if week_of(booking.start) == week]


def total_minutes(bookings):
    return sum(booking.end - booking.start for booking in bookings)


class Store:
    def __init__(self):
        self._rooms = {}
        self._bookings = {}
        self._last_number = 0
        self._last_series = 0
        self._now = 0  # the present time
        self._hours = ALL_DAY
        self._quotas = {}  # person -> minutes a week, or None for no limit
        self._confirm_minutes = None  # None: no confirmation is needed
        self._confirmed = set()  # numbers of the confirmed bookings
        self.outbox = Outbox()
        self.waiting = WaitingList()
        self.blocks = BlockList()

    @property
    def now(self):
        """The present time."""
        return self._now

    def set_now(self, time):
        """Set the present time, which never goes back.

        Waiting requests that would start before it end. Bookings that were
        not confirmed in time are cancelled.
        """
        self._now = time
        self.waiting.remove_all_starting_before(time)
        self._cancel_unconfirmed()

    def _cancel_unconfirmed(self):
        """Cancel the unconfirmed bookings that start too soon after now.

        Those that have started stay.
        """
        if self._confirm_minutes is None:
            return
        deadline = self._now + self._confirm_minutes
        for booking in list(self._bookings.values()):
            if booking.number in self._confirmed:
                continue
            if self._now <= booking.start < deadline:
                self._end(booking)

    def set_confirm(self, minutes):
        """Set how early to confirm and return the value valid until now."""
        before, self._confirm_minutes = self._confirm_minutes, minutes
        return before

    def confirm(self, number):
        [booking] = self._find_to_change(number)
        self._confirmed.add(booking.number)

    def _has_started(self, start):
        """Say whether what begins at `start` began before now."""
        return start < self._now

    def _check_not_past(self, start):
        if self._has_started(start):
            raise Refused("past")

    def add_room(self, name, seats):
        self._add_new_room(Room(name, seats))

    def join_rooms(self, name, parts):
        """Add a room that consists of the rooms named in `parts`."""
        parts = frozenset(parts)
        if len(parts) < 2 or any(map(self._is_joined, parts)):
            raise Refused("bad_value")
        for part in parts:
            self._check_room(part)
        seats = sum(self._rooms[part].seats for part in parts)
        self._add_new_room(Room(name, seats, parts=parts))

    def _is_joined(self, name):
        """Say whether there is a joined room of this name."""
        return name in self._rooms and bool(self._rooms[name].parts)

    def _add_new_room(self, room):
        if room.name in self._rooms:
            raise Refused("exists")
        self._rooms[room.name] = room

    def remove_room(self, name):
        """Remove a room, and every joined room it is a part of."""
        self._check_room(name)
        joined = [r.name for r in self._rooms.values() if name in r.parts]
        for removed in [name, *joined]:
            self._remove_one_room(removed)

    def _remove_one_room(self, name):
        """Remove a room, with its bookings, waiting requests and blocks.

        Whatever is kept for a room must end here, so that a new room of the
        same name has nothing of it.
        """
        for booking in self.bookings_in(name):
            self._end(booking)
        self.waiting.remove_all_in(name)
        self.blocks.remove_all_in(name)
        del self._rooms[name]

    def rooms(self):
        """Return all rooms, in no promised order."""
        return list(self._rooms.values())

    def set_gap(self, name, minutes):
        """Set the room's gap and return the one valid until now."""
        self._check_room(name)
        room = self._rooms[name]
        self._rooms[name] = room._replace(gap=minutes)
        return room.gap

    def set_hours(self, hours):
        """Set the opening hours and return those valid until now."""
        before, self._hours = self._hours, hours
        return before

    def set_quota(self, person, minutes):
        """Set the person's weekly quota and return the one valid until now."""
        before = self._quotas.get(person)
        self._quotas[person] = minutes
        return before

    def rename_person(self, old, new):
        """Give a person a new name, without a message.

        If someone has that name already, the two become one person. Whatever
        is kept for a person must be renamed here.
        """
        rename_in(self._bookings, old, new)
        self.waiting.rename_person(old, new)
        self.outbox.rename_person(old, new)
        self._rename_quota(old, new)

    def _rename_quota(self, old, new):
        """Keep the quota of `new`; only if it has none, that of `old` counts."""
        old_quota = self._quotas.pop(old, None)
        if self._quotas.get(new) is None:
            self._quotas[new] = old_quota

    def book(self, room, start, end, person, people):
        """Book the room and return the new booking."""
        booking = self._plan(room, Span(start, end), person, people)
        self._add([booking])
        return booking

    def book_series(self, room, spans, person, people):
        """Book the room for every span, as one series, or not at all.

        `spans` come in the order of time. Return the series number and the
        new bookings.
        """
        series = self._last_series + 1
        planned = []
        for span in spans:
            planned.append(
                self._plan(room, span, person, people, series, planned)
            )
        self._last_series = series
        self._add(planned)
        return series, planned

    def _plan(self, room, span, person, people, series=None, planned=()):
        """Return a new booking that passed all checks, without storing it.

        `planned` are those to be stored before it.
        """
        number = self._last_number + len(planned) + 1
        booking = Booking(
            number, room, span.start, span.end, person, people, series
        )
        self._check_placement(booking, planned)
        return booking

    def _add(self, planned):
        for booking in planned:
            self._last_number = booking.number
            self._keep(booking, "booked")

    def move(self, number, room, start, end):
        """Give a booking a new place and time and return it as it is then."""
        # Checked here too, as unknown_room comes before unknown_booking.
        self._check_room(room)
        [old] = self._find_to_change(number)
        moved = old._replace(room=room, start=start, end=end)
        self._check_placement(moved)
        self._keep(moved, "moved")
        return moved

    def swap(self, first, second):
        """Let two bookings exchange their rooms and times.

        Return both as they are then.
        """
        one, other = self._find_to_change(first, second)
        swapped = [_put_in_place_of(one, other), _put_in_place_of(other, one)]
        self._check_placements_together(swapped)
        for booking in swapped:
            self._keep(booking, "moved")
        return swapped

    def _check_placements_together(self, changed):
        """Refuse changes of several bookings that may not all be made.

        Each is checked as if the others were made. Of all their errors, the
        first in ERROR_ORDER is answered.
        """
        codes = []
        for booking in changed:
            try:
                self._check_placement(booking, changed)
            except Refused as refusal:
                codes.append(refusal.code)
        if codes:
            raise Refused(min(codes, key=ERROR_ORDER.index))

    def block(self, room, start, end):
        """Close the room for a time, cancel what overlaps it, return it.

        What overlaps it in any room in its way is cancelled, unless it has
        started. Only an overlap cancels: a booking closer than the gap stays.
        """
        self._check_room(room)
        self._check_not_past(start)
        block = self.blocks.add(room, start, end)
        for booking in self._bookings_in_way_of(room, self._bookings.values()):
            if self._has_started(booking.start):
                continue
            if block.span().overlaps(booking.span()):
                self._end(booking)
        return block

    def _check_placement(self, booking, planned=()):
        """Refuse a booking that may not be put into its room at its times.

        Every command that puts a booking to a time must pass this check.
        `booking` is as it would be afterwards; if it is stored already, its
        old time is no obstacle and does not count. `planned` are new or changed
        bookings not yet stored that count as if they were.
        """
        self._check_room(booking.room)
        wanted = booking.span()
        self._check_not_past(booking.start)
        if booking.people > self._rooms[booking.room].seats:
            raise Refused("too_small")
        if not self._hours.holds(wanted):
            raise Refused("outside_hours")
        if any(map(wanted.overlaps, self._blocked_spans(booking.room))):
            raise Refused("blocked")
        others = self._others(booking.number, planned)
        self._check_quota(booking, others)
        if any(map(wanted.overlaps, self._taken_spans(booking.room, others))):
            raise Refused("taken")

    def _others(self, number, planned):
        """Return all bookings but the one numbered `number`.

        Those in `planned` come as planned, not as stored.
        """
        changed = {booking.number: booking for booking in planned}
        bookings = {**self._bookings, **changed}
        bookings.pop(number, None)
        return list(bookings.values())

    def _check_quota(self, booking, others):
        """Refuse a booking that takes its person over the quota of its week."""
        quota = self._quotas.get(booking.person)
        if quota is None:
            return
        own = [other for other in others if other.person == booking.person]
        same_week = in_week(own, week_of(booking.start))
        if total_minutes([*same_week, booking]) > quota:
            raise Refused("over_quota")

    def free_stretches(self, room, day):
        """Return the longest stretches of the day open to any booking.

        They rest on the same present time, hours, blocks and taken spans as
        _check_placement. A new rule about when a booking is possible must
        count in both.
        """
        self._check_room(room)
        taken = self._taken_spans(room, self._bookings.values())
        past = Span(0, self._now)
        closed = [past, *self._blocked_spans(room), *taken]
        return subtract(self._hours.span_on(day), closed)

    def earliest_start(self, room, day, minutes):
        """Return when the room is first free that long on the day, or None."""
        for stretch in self.free_stretches(room, day):
            if stretch.end - stretch.start >= minutes:
                return stretch.start
        return None

    def _names_in_way_of(self, room):
        """Return the names of the rooms in the room's way, its own included."""
        wanted = self._rooms[room]
        return {r.name for r in self._rooms.values() if r.in_way_of(wanted)}

    def _bookings_in_way_of(self, room, bookings):
        """Return those of `bookings` whose room is in the room's way."""
        names = self._names_in_way_of(room)
        return [booking for booking in bookings if booking.room in names]

    def _gap_between(self, room, other):
        """Return the gap to keep in `room` from what is in the room `other`."""
        return max(self._rooms[room].gap, self._rooms[other].gap)

    def _blocked_spans(self, room):
        """Return the times blocks take from a booking of the room.

        Those of rooms in its way take any, each with its gap. The times come
        in no promised order.
        """
        return [
            span.widened(self._gap_between(room, name))
            for name in self._names_in_way_of(room)
            for span in self.blocks.spans_in(name)
        ]

    def _taken_spans(self, room, bookings):
        """Return the times `bookings` take from a booking of the room.

        Only those in rooms in its way take any, each with its gap. The times
        come in no promised order.
        """
        return [
            booking.span().widened(self._gap_between(room, booking.room))
            for booking in self._bookings_in_way_of(room, bookings)
        ]

    def cancel(self, number):
        [booking] = self._find_to_change(number)
        self._end(booking)

    def cancel_series(self, series):
        """Cancel what has not started of a series; return how many."""
        found = self._find_series(series)
        for booking in found:
            self._end(booking)
        return len(found)

    # Only _keep and _end create, move or end bookings, so that none of this
    # goes without its message. A new name of the person sends none.
    def _keep(self, booking, kind):
        """Store a new or moved booking; `kind` is that of its message.

        One that gets a new place or time must be confirmed again.
        """
        old = self._bookings.get(booking.number)
        if old and not booking.same_place_and_time(old):
            self._confirmed.discard(booking.number)
        self._bookings[booking.number] = booking
        self.outbox.note(kind, booking)

    def _end(self, booking):
        """Delete a booking; one that has started goes without a message."""
        del self._bookings[booking.number]
        self._confirmed.discard(booking.number)
        if not self._has_started(booking.start):
            self.outbox.note("cancelled", booking)

    def _find(self, number):
        # The type check keeps 1.0 from standing for booking 1.
        if type(number) is not int or number not in self._bookings:
            raise Refused("unknown_booking")
        return self._bookings[number]

    def _find_to_change(self, *numbers):
        """Return these bookings, to be moved or cancelled.

        All are looked up first, as unknown_booking comes before past.
        """
        found = [self._find(number) for number in numbers]
        for booking in found:
            self._check_not_past(booking.start)
        return found

    def _find_series(self, series):
        """Return the bookings of a series yet to start, at least one."""
        # The type check keeps null from naming the bookings without series.
        found = [
            b
            for b in self._bookings.values()
            if b.series == series and not self._has_started(b.start)
        ]
        if type(series) is not int or not found:
            raise Refused("unknown_series")
        return found

    def bookings_in(self, room):
        """Return the room's bookings, in no promised order."""
        self._check_room(room)
        return [b for b in self._bookings.values() if b.room == room]

    def bookings_on(self, day):
        """Return the bookings of all rooms on a day, in no promised order."""
        return [
            b for b in self._bookings.values() if day_of(b.start) == day
        ]

    def is_confirmed(self, number):
        return number in self._confirmed

    def waiting_in(self, room):
        """Return the room's waiting requests, in the order of the numbers."""
        self._check_room(room)
        return self.waiting.in_room(room)

    def blocks_in(self, room):
        """Return the room's blocks, in the order of the numbers."""
        self._check_room(room)
        return self.blocks.in_room(room)

    def _check_room(self, room):
        if room not in self._rooms:
            raise Refused("unknown_room")

    def minutes_used_in(self, week):
        """Return for every room name how many minutes of the week it is booked.

        A booking of a joined room counts for its parts too, not the other way
        round.
        """
        used = dict.fromkeys(self._rooms, 0)
        for booking in in_week(self._bookings.values(), week):
            for name in self._rooms[booking.room].used_by_booking():
                used[name] += total_minutes([booking])
        return used

    def minutes_booked_by(self, persons):
        """Return the minutes these persons have booked altogether."""
        return total_minutes(
            b for b in self._bookings.values() if b.person in persons
        )
