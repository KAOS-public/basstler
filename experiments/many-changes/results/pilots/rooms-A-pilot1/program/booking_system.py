"""Rooms, their bookings and their blocks, kept in memory.

Each command method returns the fields of its answer, or raises Refused.
A method checks for errors in the order the requirements rank them:
bad_value, unknown_room, unknown_booking, unknown_series, unknown_waiting,
unknown_block, exists, past, too_small, outside_hours, blocked, over_quota,
taken, nothing_free.
"""

from dataclasses import dataclass, replace


MINUTES_PER_DAY = 24 * 60
MINUTES_PER_WEEK = 7 * MINUTES_PER_DAY


class Refused(Exception):
    """A command that is not carried out; its argument is the error code."""


@dataclass
class Room:
    name: str
    seats: int
    gap: int = 0  # minutes that must stay free between two bookings
    parts: frozenset = frozenset()  # names of its rooms, if it is a joined one

    @property
    def space(self):
        """The names of the unjoined rooms whose floor this room covers."""
        return self.parts or {self.name}

    @property
    def used_by_booking(self):
        """The names of the rooms that a booking of this one counts for."""
        return {self.name} | self.parts

    def is_in_way_of(self, other):
        return not self.space.isdisjoint(other.space)

    def as_answer(self):
        return {"room": self.name, "seats": self.seats}


def in_list_order(rooms):
    """The order that every list of rooms has."""
    return sorted(rooms, key=lambda room: (room.seats, room.name))


def room_list(rooms):
    """The form of every list of rooms in an answer."""
    return [room.as_answer() for room in in_list_order(rooms)]


@dataclass
class Booking:
    number: int
    room: str
    start: int
    end: int
    person: str
    people: int
    series: int | None = None  # the series it was booked in, if any
    confirmed: bool = False  # for its present place and time

    @property
    def time(self):
        return self.start, self.end

    @property
    def place_and_time(self):
        return self.room, self.start, self.end

    @property
    def minutes(self):
        return self.end - self.start

    @property
    def day(self):
        # A booking never reaches into a second day.
        return self.start // MINUTES_PER_DAY

    @property
    def week(self):
        # A booking never reaches into a second day, so also not week.
        return self.start // MINUTES_PER_WEEK

    def at_place_of(self, other):
        """This booking in the room and at the time of the other one."""
        return replace(self, room=other.room, start=other.start, end=other.end)

    def taken_time(self, gap):
        """The (start, end) that no other booking may overlap.

        It is the booking's own time, widened by the gap on both sides.
        """
        return self.start - gap, self.end + gap

    def as_answer(self):
        return {"booking": self.number, **self.asked_fields()}

    def asked_fields(self):
        """What an answer tells about the booking besides its number."""
        return {
            "start": self.start,
            "end": self.end,
            "person": self.person,
            "people": self.people,
        }

    def as_plan_entry(self):
        return {
            **self.as_answer(),
            "room": self.room,
            "confirmed": self.confirmed,
        }

    def as_message(self, kind):
        return {
            "kind": kind,
            "booking": self.number,
            "room": self.room,
            "start": self.start,
            "end": self.end,
        }


@dataclass
class WaitingRequest:
    """A booking that was taken and is made as soon as the rules allow it."""

    number: int
    booking: Booking  # as asked for; it gets its real number when it is made

    def as_answer(self):
        return {"waiting": self.number, **self.booking.asked_fields()}


@dataclass
class Block:
    """A time in which a room is closed, for repairs."""

    room: str
    start: int
    end: int

    @property
    def time(self):
        return self.start, self.end


@dataclass
class OpeningHours:
    """The hours of every day, in minutes from the beginning of the day."""

    open: int = 0
    close: int = MINUTES_PER_DAY

    def on_day(self, day):
        """The (start, end) of the open time on that day."""
        day_start = day * MINUTES_PER_DAY
        return day_start + self.open, day_start + self.close

    def contains(self, start, end):
        # An end on a later day than the start is past that day's closing.
        opening, closing = self.on_day(start // MINUTES_PER_DAY)
        return opening <= start and end <= closing


def minutes_in_week(bookings, week):
    """How many minutes those of the bookings in that week last together."""
    return sum(b.minutes for b in bookings if b.week == week)


def overlap(first, second):
    """Whether two (start, end) times have a minute in common."""
    return first[0] < second[1] and second[0] < first[1]


def stretches_between(window, closed):
    """The parts of the window outside all closed times, earliest first."""
    start, end = window
    stretches = []
    for closed_start, closed_end in sorted(closed):
        stretches.append((start, min(closed_start, end)))
        start = max(start, closed_end)
    stretches.append((start, end))
    return [(first, last) for first, last in stretches if first < last]


def check_whole(value, minimum, maximum=None):
    # bool is a subclass of int, but true and false are not numbers in JSON.
    whole = isinstance(value, int) and not isinstance(value, bool)
    too_large = maximum is not None and whole and value > maximum
    if not whole or value < minimum or too_large:
        raise Refused("bad_value")


def optional_whole(command, field, minimum):
    """The checked whole number of the field, or None if the command says null."""
    # None has a meaning, so a missing value must not be read as None.
    if field not in command:
        raise Refused("bad_value")
    value = command[field]
    if value is not None:
        check_whole(value, minimum)
    return value


def check_times(start, end):
    check_whole(start, minimum=0)
    check_whole(end, minimum=start + 1)


def part_names(value):
    """The checked, different names of the rooms that are to be joined."""
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise Refused("bad_value")
    names = frozenset(value)
    if len(names) < 2:
        raise Refused("bad_value")
    return names


def booking_values(command):
    """The checked start, end and people of a command that books."""
    start, end = command["start"], command["end"]
    people = command.get("people", 1)
    check_times(start, end)
    check_whole(people, minimum=1)
    return start, end, people


class BookingSystem:
    def __init__(self):
        self._rooms = {}  # name -> Room
        self._bookings = {}  # number -> Booking; cancelled ones are removed
        # (person, message), oldest first. A list, because a person may be
        # any JSON value, also one that cannot be a dict key.
        self._messages = []
        # (person, minutes per week), only for persons with a limit. A list
        # for the same reason as the messages.
        self._quotas = []
        self._last_number = 0
        self._last_series = 0
        # number -> WaitingRequest, in the order of the numbers; those that
        # have ended are removed.
        self._waiting = {}
        self._last_waiting = 0
        # number -> Block; those that have ended are removed.
        self._blocks = {}
        self._last_block = 0
        self._hours = OpeningHours()
        self._now = 0  # the present time, as the program was last told
        # How long before its start a booking must be confirmed, or None if
        # no confirmation is needed.
        self._confirm_minutes = None

    def now(self, command):
        time = command.get("time")
        check_whole(time, minimum=self._now)
        self._now = time
        self._end_overdue_waiting()
        self._cancel_unconfirmed()
        return {}

    def set_hours(self, command):
        opening, closing = command.get("open"), command.get("close")
        check_whole(opening, minimum=0)
        check_whole(closing, minimum=opening + 1, maximum=MINUTES_PER_DAY)
        self._hours = OpeningHours(opening, closing)
        return {}

    def add_room(self, command):
        name, seats = command["room"], command.get("seats")
        check_whole(seats, minimum=1)
        self._add_new_room(Room(name, seats))
        return {}

    def join(self, command):
        name, parts = command["room"], part_names(command.get("parts"))
        known = [self._rooms[part] for part in parts if part in self._rooms]
        if any(room.parts for room in known):
            raise Refused("bad_value")
        if len(known) < len(parts):
            raise Refused("unknown_room")
        seats = sum(room.seats for room in known)
        self._add_new_room(Room(name, seats, parts=parts))
        return {}

    def remove_room(self, command):
        name = self._existing_room(command).name
        joined = [r.name for r in self._rooms.values() if name in r.parts]
        self._remove_rooms({name, *joined})
        return {}

    def rooms(self, command):
        return {"rooms": room_list(self._rooms.values())}

    def set_gap(self, command):
        minutes = command.get("minutes")
        check_whole(minutes, minimum=0)
        self._existing_room(command).gap = minutes
        return {}

    def set_quota(self, command):
        minutes = optional_whole(command, "minutes", minimum=0)
        self._store_quota(command["person"], minutes)
        return {}

    def rename_person(self, command):
        old, new = command["person"], command["name"]
        # Under its own name there is nothing to change or to merge.
        if old != new:
            self._rename_in_bookings(old, new)
            self._rename_in_messages(old, new)
            self._rename_quota(old, new)
        return {}

    def set_confirm(self, command):
        self._confirm_minutes = optional_whole(command, "minutes", minimum=1)
        return {}

    def book(self, command):
        start, end, people = booking_values(command)
        room = self._existing_room(command)
        booking = Booking(
            self._last_number + 1,
            room.name,
            start,
            end,
            command["person"],
            people,
        )
        try:
            self._add_bookings([booking])
        except Refused as refusal:
            if str(refusal) != "taken" or command.get("wait") is not True:
                raise
            return {"waiting": self._add_waiting(booking)}
        return {"booking": booking.number}

    def book_series(self, command):
        start, end, people = booking_values(command)
        every, times = command.get("every"), command.get("times")
        check_whole(every, minimum=1)
        check_whole(times, minimum=1)
        room = self._existing_room(command)
        person, series = command["person"], self._last_series + 1
        planned = []
        for turn in range(times):
            shift = turn * every * MINUTES_PER_DAY
            booking = Booking(
                self._last_number + 1 + turn,
                room.name,
                start + shift,
                end + shift,
                person,
                people,
                series,
            )
            planned.append(booking)
        self._add_bookings(planned)
        self._last_series = series
        return {"series": series, "bookings": [b.number for b in planned]}

    def move(self, command):
        start, end = command["start"], command["end"]
        check_times(start, end)
        room = self._existing_room(command)
        booking = self._existing_booking(command)
        moved = replace(booking, room=room.name, start=start, end=end)
        self._check_can_place([moved])
        self._change_bookings(placed=[moved])
        return {}

    def swap(self, command):
        first_number, second_number = command["first"], command["second"]
        # Only whole numbers can name a booking; true must not equal 1.
        if type(first_number) is int and type(second_number) is int:
            if first_number == second_number:
                raise Refused("bad_value")
        first = self._existing_booking(command, "first")
        second = self._existing_booking(command, "second")
        swapped = [first.at_place_of(second), second.at_place_of(first)]
        self._check_can_place(swapped)
        self._change_bookings(placed=swapped)
        return {}

    def confirm(self, command):
        booking = self._existing_booking(command)
        self._check_not_past(booking.start)
        booking.confirmed = True
        return {}

    def cancel(self, command):
        booking = self._existing_booking(command)
        self._check_not_past(booking.start)
        self._change_bookings(ended=[booking])
        return {}

    def cancel_series(self, command):
        remaining = self._existing_series(command)
        self._change_bookings(ended=remaining)
        return {"cancelled": len(remaining)}

    def cancel_waiting(self, command):
        del self._waiting[self._existing_waiting(command).number]
        return {}

    def block(self, command):
        start, end = command["start"], command["end"]
        check_times(start, end)
        room = self._existing_room(command)
        number = self._add_block(Block(room.name, start, end))
        overlapping = [
            booking
            for booking in self._bookings_in_way_of(room)
            if overlap(booking.time, (start, end))
            and not self._has_started(booking)
        ]
        self._change_bookings(ended=overlapping)
        return {"block": number}

    def unblock(self, command):
        number = command["block"]
        self._existing_numbered(self._blocks, number, "unknown_block")
        del self._blocks[number]
        return {}

    def waiting(self, command):
        room = self._existing_room(command).name
        return {"waiting": [r.as_answer() for r in self._waiting_in(room)]}

    def bookings(self, command):
        in_room = self._bookings_in(self._existing_room(command).name)
        in_room.sort(key=lambda booking: booking.start)
        return {"bookings": [booking.as_answer() for booking in in_room]}

    def plan(self, command):
        day = command.get("day")
        check_whole(day, minimum=0)
        on_day = [
            booking
            for room in in_list_order(self._rooms.values())
            for booking in self._bookings_in(room.name)
            if booking.day == day
        ]
        # Sorting keeps the list order of the rooms for equal starts.
        on_day.sort(key=lambda booking: booking.start)
        return {"bookings": [booking.as_plan_entry() for booking in on_day]}

    def free(self, command):
        day = command.get("day")
        check_whole(day, minimum=0)
        room = self._existing_room(command)
        stretches = self._free_stretches(room, day)
        return {"free": [{"start": s, "end": e} for s, e in stretches]}

    def usage(self, command):
        week = command.get("week")
        check_whole(week, minimum=0)
        return {
            "rooms": [
                {
                    "room": room.name,
                    "minutes": minutes_in_week(self._bookings_using(room), week),
                }
                for room in in_list_order(self._rooms.values())
            ]
        }

    def find(self, command):
        people, minutes = command.get("people"), command.get("minutes")
        day = command.get("day")
        check_whole(people, minimum=1)
        check_whole(minutes, minimum=1)
        check_whole(day, minimum=0)
        # In list order, as min() keeps the first of equally early rooms.
        possible = [
            (start, room.name)
            for room in in_list_order(self._rooms.values())
            if room.seats >= people
            if (start := self._earliest_start(room, day, minutes)) is not None
        ]
        if not possible:
            raise Refused("nothing_free")
        start, name = min(possible, key=lambda found: found[0])
        return {"room": name, "start": start}

    def messages(self, command):
        person = command["person"]
        return {
            "messages": [m for to, m in self._messages if to == person]
        }

    def book_waiting(self):
        """Tries every waiting request once, in the order of their numbers.

        To be called after every accepted command.
        """
        for request in list(self._waiting.values()):
            booking = replace(request.booking, number=self._last_number + 1)
            try:
                self._add_bookings([booking])
            except Refused:
                continue  # it keeps waiting
            del self._waiting[request.number]

    def _add_new_room(self, room):
        if room.name in self._rooms:
            raise Refused("exists")
        self._rooms[room.name] = room

    def _rename_in_bookings(self, old, new):
        """Renames in the bookings and in those that are waited for."""
        waited_for = [r.booking for r in self._waiting.values()]
        for booking in [*self._bookings.values(), *waited_for]:
            if booking.person == old:
                booking.person = new

    def _rename_in_messages(self, old, new):
        # They stay in their places, so merged ones remain in the order sent.
        self._messages = [
            (new if to == old else to, message)
            for to, message in self._messages
        ]

    def _rename_quota(self, old, new):
        """Moves the old quota to the new name, unless that has its own."""
        if self._quota_of(new) is None:
            self._store_quota(new, self._quota_of(old))
        self._store_quota(old, None)

    def _remove_rooms(self, names):
        # Everything that names one of the rooms must end here: a later room
        # of the same name must have nothing of it.
        self._change_bookings(
            ended=[b for b in self._bookings.values() if b.room in names]
        )
        for name in names:
            for request in self._waiting_in(name):
                del self._waiting[request.number]
            del self._rooms[name]
        self._blocks = {
            number: block
            for number, block in self._blocks.items()
            if block.room not in names
        }

    def _add_block(self, block):
        """Closes the room for that time and returns the number of the block."""
        self._check_not_past(block.start)
        self._last_block += 1
        self._blocks[self._last_block] = block
        return self._last_block

    def _end_overdue_waiting(self):
        """Ends the requests that could now only be booked in the past."""
        self._waiting = {
            number: request
            for number, request in self._waiting.items()
            if not self._has_started(request.booking)
        }

    def _cancel_unconfirmed(self):
        """Cancels the bookings to come that should be confirmed by now."""
        if self._confirm_minutes is None:
            return
        deadline = self._now + self._confirm_minutes
        overdue = [
            booking
            for booking in self._bookings.values()
            if not booking.confirmed
            and not self._has_started(booking)
            and booking.start < deadline
        ]
        self._change_bookings(ended=overdue)

    def _has_started(self, booking):
        """Whether it started before now, so that no command may change it."""
        return booking.start < self._now

    def _add_waiting(self, booking):
        """Lets the booking wait and returns the number of the request."""
        self._last_waiting += 1
        request = WaitingRequest(self._last_waiting, booking)
        self._waiting[request.number] = request
        return request.number

    def _add_bookings(self, planned):
        """Makes new bookings: all of them or, if refused, none."""
        self._check_can_place(planned)
        self._last_number += len(planned)
        self._change_bookings(placed=planned)

    def _change_bookings(self, placed=(), ended=()):
        """The only way to create, move or end bookings; it sends messages.

        A command makes one call with all the bookings it affects, so that
        their messages are sent in the order of the booking numbers.
        "placed" are new bookings and bookings at their new room and time.
        One that gets another room or time is no longer confirmed.
        A booking that has started is ended without a message; only the
        removal of its room does that.
        """
        changes = [
            ("moved" if b.number in self._bookings else "booked", b)
            for b in placed
        ]
        changes += [("cancelled", b) for b in ended]
        for kind, booking in sorted(changes, key=lambda c: c[1].number):
            if kind == "cancelled":
                del self._bookings[booking.number]
            else:
                self._bookings[booking.number] = self._as_placed(booking)
            if not self._has_started(booking):
                message = booking.as_message(kind)
                self._messages.append((booking.person, message))

    def _as_placed(self, booking):
        """The new or moved booking, as it is to be kept."""
        old = self._bookings.get(booking.number, booking)
        if old.place_and_time == booking.place_and_time:
            return booking
        return replace(booking, confirmed=False)

    def _existing_room(self, command):
        name = command["room"]
        if name not in self._rooms:
            raise Refused("unknown_room")
        return self._rooms[name]

    def _existing_booking(self, command, field="booking"):
        return self._existing_numbered(
            self._bookings, command[field], "unknown_booking"
        )

    def _existing_series(self, command):
        """The bookings of the series not yet started, at least one."""
        number = command["series"]
        remaining = [
            b
            for b in self._bookings.values()
            if b.series == number and not self._has_started(b)
        ]
        # type() rather than isinstance(): true must not stand for series 1.
        if type(number) is not int or not remaining:
            raise Refused("unknown_series")
        return remaining

    def _existing_waiting(self, command):
        return self._existing_numbered(
            self._waiting, command["waiting"], "unknown_waiting"
        )

    def _existing_numbered(self, items, number, error):
        """The item of that number; refused with the error if there is none."""
        # type() rather than isinstance(): true must not stand for number 1.
        if type(number) is not int or number not in items:
            raise Refused(error)
        return items[number]

    def _bookings_in(self, room):
        return [b for b in self._bookings.values() if b.room == room]

    def _bookings_using(self, room):
        """The bookings of the room and of the joined rooms it is part of."""
        return [
            b
            for b in self._bookings.values()
            if room.name in self._rooms[b.room].used_by_booking
        ]

    def _waiting_in(self, room):
        return [r for r in self._waiting.values() if r.booking.room == room]

    def _bookings_in_way_of(self, room):
        return [
            b
            for b in self._bookings.values()
            if room.is_in_way_of(self._rooms[b.room])
        ]

    def _block_times_for(self, room):
        """The times of all blocks that close the room."""
        return [
            b.time
            for b in self._blocks.values()
            if room.is_in_way_of(self._rooms[b.room])
        ]

    def _taken_times(self, room, bookings):
        """The times that those of the bookings in its way take from the room."""
        return [
            b.taken_time(max(room.gap, other.gap))
            for b in bookings
            if room.is_in_way_of(other := self._rooms[b.room])
        ]

    def _free_stretches(self, room, day):
        """The (start, end) times of that day in which the room can be booked."""
        taken = self._taken_times(room, self._bookings.values())
        past = (0, self._now)
        closed = [past, *taken, *self._block_times_for(room)]
        return stretches_between(self._hours.on_day(day), closed)

    def _earliest_start(self, room, day, minutes):
        """When the room can first be booked that long on that day, or None."""
        return next(
            (
                start
                for start, end in self._free_stretches(room, day)
                if end - start >= minutes
            ),
            None,
        )

    def _check_can_place(self, placed):
        """Every command that puts bookings to a time must pass this.

        "placed" are new bookings, or moved ones as they are to be; they may
        be in different rooms. Each rule is checked for all of them before
        the next one, so that the highest ranked error is answered.
        A new rule about the times of a room must also be followed by _free_stretches().
        """
        for booking in placed:
            self._check_to_come(booking)
        for booking in placed:
            self._check_fits(booking)
        for booking in placed:
            self._check_open(booking)
        for booking in placed:
            self._check_unblocked(booking)
        self._check_quota(placed)
        self._check_free(placed)

    def _check_to_come(self, booking):
        """Neither its new time nor, if it is moved, its old one has started."""
        old = self._bookings.get(booking.number, booking)
        self._check_not_past(old.start)
        self._check_not_past(booking.start)

    def _check_not_past(self, start):
        """Every command that puts anything to a time must pass this."""
        if start < self._now:
            raise Refused("past")

    def _check_fits(self, booking):
        if booking.people > self._rooms[booking.room].seats:
            raise Refused("too_small")

    def _check_open(self, booking):
        if not self._hours.contains(booking.start, booking.end):
            raise Refused("outside_hours")

    def _check_unblocked(self, booking):
        blocks = self._block_times_for(self._rooms[booking.room])
        if any(overlap(booking.time, block) for block in blocks):
            raise Refused("blocked")

    def _check_quota(self, placed):
        # By number, so that a moved booking replaces its old self.
        afterwards = {**self._bookings, **{b.number: b for b in placed}}
        for booking in placed:
            quota = self._quota_of(booking.person)
            if quota is None:
                continue
            own = [b for b in afterwards.values() if b.person == booking.person]
            if minutes_in_week(own, booking.week) > quota:
                raise Refused("over_quota")

    def _quota_of(self, person):
        """The minutes per week the person may have, or None for no limit."""
        return next((m for p, m in self._quotas if p == person), None)

    def _store_quota(self, person, minutes):
        """Sets the person's minutes per week; None removes the limit."""
        self._quotas = [(p, m) for p, m in self._quotas if p != person]
        if minutes is not None:
            self._quotas.append((person, minutes))

    def _check_free(self, placed):
        # A moved booking does not stand in its own way.
        numbers = {b.number for b in placed}
        others = [b for b in self._bookings.values() if b.number not in numbers]
        for booking in placed:
            taken = self._taken_times(self._rooms[booking.room], others)
            if any(overlap(booking.time, other) for other in taken):
                raise Refused("taken")
            others.append(booking)  # the later ones must keep clear of it
