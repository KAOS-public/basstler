"""The rooms, their bookings, the opening hours and quotas, kept in memory.

A joined room consists of other rooms, so rooms can be in each other's way (see
Room.in_way_of); bookings and blocks count for all rooms that are.
When a time in a room is possible is told by Hotel._passed, Hours.window,
Hotel._closed and Room.occupied alone.
The check of a new booking reads them, and so do `free` and `find`.
The quotas are a rule about persons, which `free` and `find` do not follow.

Nothing is put to a time that starts before the present time, and a booking that
started before it stays as it is; only the removal of its room takes it away.
While confirmation is needed, `now` cancels the unconfirmed bookings that start
soon; a booking that is put to another room or time is unconfirmed again.

Each method checks in the order of the error codes: bad_value, unknown_room,
unknown_booking, unknown_series, unknown_waiting, unknown_block, exists,
past, too_small, outside_hours, blocked, over_quota, taken, nothing_free.
"""
from dataclasses import asdict, dataclass, field, replace
from typing import NamedTuple

from blocks import Block, BlockList
from messages import Change, Mailbox
from values import (DAY, Refused, day_asked, day_of, is_whole, new_room_name,
                    week_asked, week_of, whole_at_least, whole_between,
                    whole_or_none)
from waiting import Request, WaitingList


@dataclass
class Booking:
    booking: int
    start: int
    end: int
    person: str
    people: int
    confirmed: bool = False  # for the room and time it has now

    def listed(self):
        """Return the booking as the list of its room shows it."""
        return {"booking": self.booking, "start": self.start,
                "end": self.end, "person": self.person, "people": self.people}


class Held(NamedTuple):
    """A booking and the room that has it, or is to have it."""
    room: object  # the Room
    booking: Booking


class Move(NamedTuple):
    """A booking to be put into a room and to a time."""
    old_room: object  # the Room that holds it now
    booking: Booking  # as it is now
    room: object  # the Room it goes to
    wanted: Booking  # as it is wanted

    def is_change(self):
        """Tell whether the booking gets another room or time."""
        return (self.room is not self.old_room
                or self.wanted.start != self.booking.start
                or self.wanted.end != self.booking.end)


# The errors of _check_placement, in the order of the error codes.
PLACEMENT_ERRORS = ("past", "too_small", "outside_hours", "blocked",
                    "over_quota", "taken")


@dataclass
class Room:
    room: str
    seats: int
    gap: int = 0  # minutes to keep between bookings, and to blocks
    bookings: dict = field(default_factory=dict)  # booking number -> Booking
    parts: tuple = ()  # for a joined room, the names of the rooms it consists of

    def in_way_of(self, other):
        """Tell whether using one of the two rooms uses (a part of) the other."""
        return not self._spaces().isdisjoint(other._spaces())

    def counts_for(self, other):
        """Tell whether the time booked for this room is usage of the other:
        of itself and, for a joined room, of each of its parts.
        """
        return other is self or other.room in self.parts

    def kept_clear(self, other, start, end):
        """Return the stretch that bookings of this room may not reach into,
        for what takes up the other room from start to end: that time, widened
        on both sides by the larger gap of the two rooms.
        """
        gap = max(self.gap, other.gap)
        return start - gap, end + gap

    def occupied(self, held):
        """Return the stretches kept clear for the held bookings in the way."""
        return [self.kept_clear(other, booking.start, booking.end)
                for other, booking in held if self.in_way_of(other)]

    def _spaces(self):
        """Return the names of the unjoined rooms that this room takes up."""
        return set(self.parts) or {self.room}


@dataclass(frozen=True)
class Hours:
    """The opening hours of every day, in minutes from its beginning."""
    open: int = 0
    close: int = DAY

    def window(self, day):
        """Return the opening and closing time of the day, from day 0."""
        return day * DAY + self.open, day * DAY + self.close

    def holds(self, start, end):
        """Tell whether the time lies within one day and within its hours."""
        opens, closes = self.window(day_of(start))
        return opens <= start and end <= closes


def room_rank(room):
    """Return the sort key of the order of rooms: most seats first, then name."""
    return -room.seats, room.room


def in_room_order(rooms):
    """Return rooms in the order of every list."""
    return sorted(rooms, key=room_rank)


def room_list(rooms, field_name, value_of):
    """Return rooms as every answer lists them: each by its name, with one more
    field, whose value `value_of` tells for the room.
    """
    return [{"room": room.room, field_name: value_of(room)}
            for room in in_room_order(rooms)]


def _reaches_into(start, end, zone):
    zone_start, zone_end = zone
    return start < zone_end and zone_start < end


def _reaches_any(start, end, zones):
    return any(_reaches_into(start, end, zone) for zone in zones)


def _free_stretches(window, excluded):
    """Return the longest stretches of the window outside all excluded ones."""
    start, closes = window
    stretches = []
    # The empty zone at closing time ends the last stretch.
    for zone_start, zone_end in sorted([*excluded, (closes, closes)]):
        end = min(zone_start, closes)
        if start < end:
            stretches.append({"start": start, "end": end})
        start = max(start, zone_end)
    return stretches


def _total_minutes(bookings):
    return sum(booking.end - booking.start for booking in bookings)


def _times(request):
    """Return the start and end asked for, or refuse them with bad_value."""
    start = whole_at_least(request["start"], 0)
    return start, whole_at_least(request["end"], start + 1)


def _repeated(start, end, every, times):
    """Yield the time `times` times, `every` days apart, in the order of time."""
    for index in range(times):
        shift = index * every * DAY
        yield start + shift, end + shift


class Hotel:
    def __init__(self):
        self._rooms = {}  # room name -> Room
        self._last_number = 0  # of the bookings
        self._series = {}  # series number -> the numbers of its bookings
        self._hours = Hours()
        self._quotas = {}  # person -> minutes a week, or None for no limit
        self._mailbox = Mailbox()
        self._waiting = WaitingList()
        self._blocks = BlockList()
        self._now = 0  # the present time, in minutes from day 0
        # How long before its start a booking must be confirmed, or None.
        self._confirm_minutes = None

    def now(self, request):
        self._now = whole_at_least(request["time"], self._now)
        self._waiting.end_before(self._now)
        self._cancel_unconfirmed()
        return {}

    def add_room(self, request):
        name = new_room_name(request["room"])
        seats = whole_at_least(request["seats"], 1)
        self._add(Room(name, seats))
        return {}

    def join(self, request):
        name = new_room_name(request["room"])
        parts = self._parts(request["parts"])
        self._add(Room(name, sum(part.seats for part in parts),
                       parts=tuple(part.room for part in parts)))
        return {}

    def remove_room(self, request):
        room = self._room(request["room"])
        gone = [room, *(other for other in self._rooms.values()
                        if room.room in other.parts)]
        # Those that have started go with their room, without a message.
        self._mailbox.send(*(self._end_booking(each, booking.booking)
                             for each in gone
                             for booking in list(each.bookings.values())
                             if not self._is_past(booking.start)))
        for each in gone:
            self._discard(each)
        return {}

    def book(self, request):
        start, end = _times(request)
        people = whole_at_least(request.get("people", 1), 1)
        room = self._room(request["room"])
        person = request["person"]
        try:
            booking, = self._book(room, [(start, end)], person, people)
        except Refused as refusal:
            if refusal.args[0] != "taken" or request.get("wait") is not True:
                raise
            number = self._waiting.add(lambda number: Request(
                number, room.room, start, end, person, people))
            return {"waiting": number}
        return {"booking": booking.booking,
                "minutes": self._minutes_of([booking])}

    def book_series(self, request):
        start, end = _times(request)
        people = whole_at_least(request.get("people", 1), 1)
        every = whole_at_least(request["every"], 1)
        times = whole_at_least(request["times"], 1)
        room = self._room(request["room"])
        spans = _repeated(start, end, every, times)
        placed = self._book(room, spans, request["person"], people)
        numbers = [booking.booking for booking in placed]
        series = len(self._series) + 1
        self._series[series] = numbers
        return {"series": series, "bookings": numbers,
                "minutes": self._minutes_of(placed)}

    def move(self, request):
        start, end = _times(request)
        room = self._room(request["room"])
        old_room, booking = self._held(request["booking"])
        wanted = replace(booking, start=start, end=end)
        return self._relocate([Move(old_room, booking, room, wanted)])

    def swap(self, request):
        first, second = request["first"], request["second"]
        if is_whole(first) and first == second:
            raise Refused("bad_value")
        one_room, one = self._held(first)
        other_room, other = self._held(second)
        return self._relocate([
            Move(one_room, one, other_room,
                 replace(one, start=other.start, end=other.end)),
            Move(other_room, other, one_room,
                 replace(other, start=one.start, end=one.end))])

    def cancel(self, request):
        number = request["booking"]
        room, booking = self._held(number)
        self._refuse_past(booking.start)
        self._mailbox.send(self._end_booking(room, number))
        return {}

    def confirm(self, request):
        _, booking = self._held(request["booking"])
        self._refuse_past(booking.start)
        booking.confirmed = True
        return {}

    def set_confirm(self, request):
        minutes = whole_or_none(request["minutes"], 1)
        before, self._confirm_minutes = self._confirm_minutes, minutes
        return {"before": before}

    def cancel_series(self, request):
        left = self._left_of_series(request["series"])
        if not left:
            raise Refused("unknown_series")
        self._mailbox.send(*(self._end_booking(room, number)
                             for room, number in left))
        return {"cancelled": len(left)}

    def bookings(self, request):
        found = self._room(request["room"]).bookings.values()
        by_start = sorted(found, key=lambda booking: booking.start)
        return {"bookings": [booking.listed() for booking in by_start]}

    def plan(self, request):
        day = day_asked(request, self._now)
        of_day = [held for held in self._held_bookings()
                  if day_of(held.booking.start) == day]
        of_day.sort(key=lambda held: (held.booking.start,
                                      room_rank(held.room)))
        return {"bookings": [
            {**booking.listed(), "room": room.room,
             "confirmed": booking.confirmed}
            for room, booking in of_day]}

    def waiting(self, request):
        room = self._room(request["room"])
        return {"waiting": self._waiting.listed_for(room.room)}

    def cancel_waiting(self, request):
        self._waiting.end(request["waiting"])
        return {}

    def block(self, request):
        start, end = _times(request)
        room = self._room(request["room"])
        self._refuse_past(start)
        number = self._blocks.add(
            lambda number: Block(number, room.room, start, end))
        hit = [(other, booking.booking)
               for other, booking in self._held_bookings()
               if room.in_way_of(other)
               and not self._is_past(booking.start)
               and _reaches_into(booking.start, booking.end, (start, end))]
        self._mailbox.send(*(self._end_booking(other, each)
                             for other, each in hit))
        return {"block": number}

    def unblock(self, request):
        self._blocks.end(request["block"])
        return {}

    def blocks(self, request):
        room = self._room(request["room"])
        return {"blocks": self._blocks.listed_for(room.room)}

    def try_waiting(self):
        """Book every waiting request that all rules now allow.

        To be called after every accepted command.
        """
        self._waiting.try_all(self._book_request)

    def messages(self, request):
        return {"messages": self._mailbox.sent_to(request["person"])}

    def rooms(self, request):
        return {"rooms": room_list(self._rooms.values(), "seats",
                                   lambda room: room.seats)}

    def usage(self, request):
        week = week_asked(request, self._now)
        booked = [held for held in self._held_bookings()
                  if week_of(held.booking.start) == week]

        def minutes_of(room):
            return _total_minutes(booking for holder, booking in booked
                                  if holder.counts_for(room))

        rooms = self._rooms.values()
        return {"rooms": room_list(rooms, "minutes", minutes_of)}

    def free(self, request):
        day = day_asked(request, self._now)
        room = self._room(request["room"])
        return {"free": self._free_in(room, day)}

    def find(self, request):
        day = day_asked(request, self._now)
        people = whole_at_least(request["people"], 1)
        minutes = whole_at_least(request["minutes"], 1)
        large = [room for room in in_room_order(self._rooms.values())
                 if room.seats >= people]
        # Of equal starts, min keeps the first, so the room order decides.
        earliest = min(
            ((stretch["start"], room.room) for room in large
             for stretch in self._free_in(room, day)
             if stretch["end"] - stretch["start"] >= minutes),
            key=lambda found: found[0], default=None)
        if earliest is None:
            raise Refused("nothing_free")
        start, name = earliest
        return {"room": name, "start": start}

    def set_hours(self, request):
        opening = whole_at_least(request["open"], 0)
        closing = whole_between(request["close"], opening + 1, DAY)
        before, self._hours = self._hours, Hours(opening, closing)
        return {"before": asdict(before)}

    def set_gap(self, request):
        gap = whole_at_least(request["minutes"], 0)
        room = self._room(request["room"])
        before, room.gap = room.gap, gap
        return {"before": before}

    def rename_person(self, request):
        old, new = request["person"], request["name"]
        for _, booking in self._held_bookings():
            if booking.person == old:
                booking.person = new
        self._waiting.rename_person(old, new)
        self._mailbox.rename_person(old, new)
        self._rename_quota(old, new)
        return {}

    def set_quota(self, request):
        quota = whole_or_none(request["minutes"], 0)
        person = request["person"]
        before = self._quotas.get(person)
        self._quotas[person] = quota
        return {"before": before}

    def _rename_quota(self, old, new):
        """Give the new name the old one's quota, unless it has its own."""
        quota = self._quotas.pop(old, None)
        if self._quotas.get(new) is None:
            self._quotas[new] = quota

    def _free_in(self, room, day):
        """Return the stretches of the day in which the room can be booked."""
        excluded = [self._passed(), *self._closed(room),
                    *room.occupied(self._held_bookings())]
        return _free_stretches(self._hours.window(day), excluded)

    def _relocate(self, moves):
        """Carry out all the moves at once, or refuse and change nothing."""
        for move in moves:
            self._refuse_past(move.booking.start)
        self._check_moves(moves)
        for move in moves:
            if move.is_change():
                move.booking.confirmed = False
        for move in moves:
            del move.old_room.bookings[move.booking.booking]
        for move in moves:
            booking = move.booking
            booking.start, booking.end = move.wanted.start, move.wanted.end
            move.room.bookings[booking.booking] = booking
        self._mailbox.send(*(Change("moved", move.room.room, move.booking)
                             for move in moves))
        return {"minutes": self._minutes_of([move.booking for move in moves])}

    def _check_moves(self, moves):
        """Refuse the moves with the first error that any new place has."""
        staying = self._held_bookings(moving=[move.booking for move in moves])
        refusals = [self._refusal_of(move, moves, staying) for move in moves]
        errors = [error for error in refusals if error]
        if errors:
            raise Refused(min(errors, key=PLACEMENT_ERRORS.index))

    def _refusal_of(self, move, moves, staying):
        """Return why the new place of one move is not allowed, or None.

        The other moves count as done: their bookings are in their new places.
        """
        arrived = [Held(other.room, other.wanted)
                   for other in moves if other is not move]
        try:
            self._check_placement(move.room, move.wanted, staying + arrived)
        except Refused as refusal:
            return refusal.args[0]
        return None

    def _check_placement(self, room, wanted, held):
        """Refuse the wanted booking if it may not be put into the room.

        `held` are all other bookings as they will be: those stored that are
        not being moved, and those the same command wants besides this one.
        """
        self._refuse_past(wanted.start)
        if wanted.people > room.seats:
            raise Refused("too_small")
        if not self._hours.holds(wanted.start, wanted.end):
            raise Refused("outside_hours")
        if _reaches_any(wanted.start, wanted.end, self._closed(room)):
            raise Refused("blocked")
        if self._exceeds_quota(wanted, held):
            raise Refused("over_quota")
        if _reaches_any(wanted.start, wanted.end, room.occupied(held)):
            raise Refused("taken")

    def _book(self, room, spans, person, people):
        """Book the room for each (start, end), or refuse and book nothing.

        Each booking must meet all rules, given the ones before it.
        """
        held = self._held_bookings()
        placed = []
        for start, end in spans:
            number = self._last_number + len(placed) + 1
            booking = Booking(number, start, end, person, people)
            self._check_placement(room, booking, held)
            held.append(Held(room, booking))
            placed.append(booking)
        room.bookings.update((booking.booking, booking) for booking in placed)
        self._last_number += len(placed)
        self._mailbox.send(*(Change("booked", room.room, booking)
                             for booking in placed))
        return placed

    def _book_request(self, request):
        """Make the booking a waiting request asks for, or raise Refused."""
        self._book(self._room(request.room), [(request.start, request.end)],
                   request.person, request.people)

    def _end_booking(self, room, number):
        """Remove the booking and return the change to tell its person."""
        return Change("cancelled", room.room, room.bookings.pop(number))

    def _cancel_unconfirmed(self):
        """Cancel the unconfirmed bookings that start too soon from now."""
        if self._confirm_minutes is None:
            return
        limit = self._now + self._confirm_minutes
        self._mailbox.send(*(
            self._end_booking(room, booking.booking)
            for room, booking in self._held_bookings()
            if not booking.confirmed
            and not self._is_past(booking.start)
            and booking.start < limit))

    def _left_of_series(self, series):
        """Return (room, number) for each booking of the series still to cancel."""
        numbers = self._series.get(series, []) if is_whole(series) else []
        held = ((self._find_holder(number), number) for number in numbers)
        return [(room, number) for room, number in held
                if room and not self._is_past(room.bookings[number].start)]

    def _passed(self):
        """Return the stretch of time before the present time."""
        return 0, self._now

    def _is_past(self, start):
        """Tell whether what starts then starts before the present time."""
        return start < self._passed()[1]

    def _refuse_past(self, start):
        if self._is_past(start):
            raise Refused("past")

    def _minutes_of(self, placed):
        """Return the minutes booked altogether by the persons of the bookings.

        Every command that gives bookings a place and time answers with this.
        """
        persons = {booking.person for booking in placed}
        return _total_minutes(booking for _, booking in self._held_bookings()
                              if booking.person in persons)

    def _exceeds_quota(self, wanted, held):
        """Tell whether the person would have too many minutes that week."""
        quota = self._quotas.get(wanted.person)
        if quota is None:
            return False
        week = week_of(wanted.start)
        others = [booking for _, booking in held
                  if booking.person == wanted.person
                  and week_of(booking.start) == week]
        return quota < _total_minutes([*others, wanted])

    def _held_bookings(self, moving=()):
        """Return all stored bookings but those being moved, with their room."""
        return [Held(room, booking) for room in self._rooms.values()
                for booking in room.bookings.values()
                if all(booking is not moved for moved in moving)]

    def _closed(self, room):
        """Return the stretches that blocks close for bookings of the room."""
        return [room.kept_clear(other, start, end)
                for other in self._rooms.values() if room.in_way_of(other)
                for start, end in self._blocks.closed(other.room)]

    def _parts(self, names):
        """Return the rooms to be joined, each once, or refuse the names."""
        distinct = list(dict.fromkeys(names))
        joined = any(name in self._rooms and self._rooms[name].parts
                     for name in distinct)
        if len(distinct) < 2 or joined:
            raise Refused("bad_value")
        return [self._room(name) for name in distinct]

    def _add(self, room):
        if room.room in self._rooms:
            raise Refused("exists")
        self._rooms[room.room] = room

    def _discard(self, room):
        """Forget the room and what it owns, also the bookings it still has."""
        # Both are kept by the name, which a new room may get.
        self._waiting.end_room(room.room)
        self._blocks.end_room(room.room)
        del self._rooms[room.room]

    def _room(self, name):
        if name not in self._rooms:
            raise Refused("unknown_room")
        return self._rooms[name]

    def _held(self, number):
        """Return the room and the booking of this number."""
        room = self._room_holding(number)
        return room, room.bookings[number]

    def _room_holding(self, number):
        room = self._find_holder(number) if is_whole(number) else None
        if room is None:
            raise Refused("unknown_booking")
        return room

    def _find_holder(self, number):
        """Return the room that has the booking of this number, or None."""
        return next((room for room in self._rooms.values()
                     if number in room.bookings), None)
