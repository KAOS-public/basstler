"""The rooms, their bookings and the commands on them."""

from contextlib import contextmanager
from typing import Callable, NamedTuple, Optional

from values import (
    MINUTES_PER_DAY, PLACE_ERRORS, Refused, new_room_name, whole_number,
    whole_number_or_none)


MINUTES_PER_WEEK = 7 * MINUTES_PER_DAY


class Room(NamedTuple):
    seats: int
    gap: int = 0  # minutes wanted between two bookings
    parts: tuple = ()  # the names of the rooms a joined room consists of

    def seats_enough(self, people):
        return people <= self.seats


class Booking(NamedTuple):
    room: str
    start: int
    end: int
    person: str
    people: int
    series: Optional[int] = None  # the number of its series, if in one
    confirmed: bool = False  # for its present place and time

    def place(self):
        """Where and when it is."""
        return self.room, self.start, self.end


class Block(NamedTuple):
    """A time for which a room is closed."""

    room: str
    start: int
    end: int  # the first minute after it


class Message(NamedTuple):
    """What a person is told about one of their bookings."""

    kind: str  # "booked", "moved" or "cancelled"
    booking: int
    room: str
    start: int
    end: int


class Hours(NamedTuple):
    """The opening hours, in minutes from the beginning of each day."""

    open: int
    close: int

    def on(self, day):
        """The (start, end) that is open on that day."""
        day_begin = day * MINUTES_PER_DAY
        return day_begin + self.open, day_begin + self.close

    def contain(self, start, end):
        """Whether the time lies within the hours of a single day."""
        opening, closing = self.on(day_of(start))
        return opening <= start and end <= closing


def day_of(time):
    return time // MINUTES_PER_DAY


def week_of(time):
    return time // MINUTES_PER_WEEK


def total_minutes(bookings):
    return sum(b.end - b.start for b in bookings)


def overlaps(wanted, start, end):
    """Whether the wanted time and the one from start to end share a minute."""
    return wanted.start < end and start < wanted.end


def in_rooms(numbered, rooms):
    """The (number, entry) pairs of these rooms."""
    return [(n, entry) for n, entry in numbered.items() if entry.room in rooms]


def in_room(numbered, room):
    """The (number, entry) pairs of one room."""
    return in_rooms(numbered, {room})


def drop_room(numbered, room):
    """Remove the entries of one room."""
    for number, _ in in_room(numbered, room):
        del numbered[number]


def rename_in(numbered, old, new):
    """Give the entries of one person to another name."""
    for number, entry in numbered.items():
        if entry.person == old:
            numbered[number] = entry._replace(person=new)


def stretches_between(start, end, closed):
    """The longest (start, end) pieces of a time that no closed one touches."""
    for closed_start, closed_end in [*sorted(closed), (end, end)]:
        stop = min(closed_start, end)
        if start < stop:
            yield start, stop
        start = max(start, closed_end)


class System:
    def __init__(self):
        self.now = 0  # the present time, as last told
        self.rooms = {}  # name -> Room
        self.bookings = {}  # number -> Booking, cancelled ones removed
        self.last_booking = 0
        self.last_series = 0
        self.waiting = {}  # number -> Booking wanted, ended ones removed
        self.last_waiting = 0
        self.blocks = {}  # number -> Block, ended ones removed
        self.last_block = 0
        self.hours = Hours(0, MINUTES_PER_DAY)
        self.confirm_minutes = None  # None: no confirmation is needed
        self.quotas = {}  # person -> minutes per week, None for no limit
        self.messages = []  # (person, Message) of all sent, oldest first
        self.unsent = {}  # number -> (kind, Booking) of the running command

    def put_booking(self, number, booking):
        """Every command that creates or moves a booking must do it here."""
        old = self.bookings.get(number)
        kind = "booked" if old is None else "moved"
        if old is not None and old.place() != booking.place():
            booking = booking._replace(confirmed=False)
        self.bookings[number] = booking
        self.unsent[number] = kind, booking

    def end_booking(self, number):
        """Every command that ends a booking must do it here.

        Nobody is told of the end of a booking that had started.
        """
        booking = self.bookings.pop(number)
        if not self.before_now(booking.start):
            self.unsent[number] = "cancelled", booking

    def confirm_booking(self, number):
        """Mark the booking as confirmed; this moves nothing, so no message."""
        self.bookings[number] = self.bookings[number]._replace(confirmed=True)

    def end_unconfirmed(self):
        """End the bookings that should have been confirmed by now."""
        if self.confirm_minutes is None:
            return
        due = self.now + self.confirm_minutes  # the first start not yet due
        for number, booking in list(self.bookings.items()):
            if (not booking.confirmed and booking.start < due
                    and not self.before_now(booking.start)):
                self.end_booking(number)

    def before_now(self, start):
        """Whether what starts then has started before the present time."""
        return start < self.now

    def check_not_past(self, start):
        """Call this before putting anything to a time or changing a booking.

        `start` is that of the wanted time, or of the booking to be changed.
        """
        if self.before_now(start):
            raise Refused("past")

    def advance_to(self, time):
        """Set the present time.

        Waiting requests it has passed end, and so do bookings that are now
        due and not confirmed.
        """
        self.now = time
        for number, wanted in list(self.waiting.items()):
            if self.before_now(wanted.start):
                del self.waiting[number]
        self.end_unconfirmed()

    def add_waiting(self, wanted):
        """Keep the wanted booking as a waiting request; return its number."""
        self.last_waiting += 1
        self.waiting[self.last_waiting] = wanted
        return self.last_waiting

    def try_waiting(self):
        """Book each waiting request that the rules now allow, by number."""
        for number, wanted in sorted(self.waiting.items()):
            try:
                add_booking(self, wanted)
            except Refused:
                continue
            del self.waiting[number]

    @contextmanager
    def all_or_nothing(self):
        """Take back all changes of bookings if one of them is refused."""
        saved = dict(self.bookings), dict(self.unsent), self.last_booking
        try:
            yield
        except Refused:
            self.bookings, self.unsent, self.last_booking = saved
            raise

    def send_messages(self):
        """Tell each person what the command did, by booking number."""
        for number, (kind, booking) in sorted(self.unsent.items()):
            message = Message(
                kind, int(number),  # a command may name it as 1.0
                booking.room, booking.start, booking.end)
            self.messages.append((booking.person, message))
        self.unsent.clear()

    def rename_person(self, old, new):
        """Give all that is kept for a person to another name.

        Of two quotas, that of the new name stays. No booking gets another
        place or time, so there is no message.
        """
        for numbered in (self.bookings, self.waiting):
            rename_in(numbered, old, new)
        self.messages = [(new if person == old else person, message)
                         for person, message in self.messages]
        quota = self.quotas.pop(old, None)
        if self.quotas.get(new) is None:
            self.quotas[new] = quota

    def check_room(self, room):
        if room not in self.rooms:
            raise Refused("unknown_room")

    def is_joined(self, name):
        return name in self.rooms and bool(self.rooms[name].parts)

    def parts_of(self, name):
        """The single rooms that whoever uses this room uses."""
        return set(self.rooms[name].parts) or {name}

    def rooms_in_way(self, room):
        """The names of the rooms in this room's way, itself included."""
        used = self.parts_of(room)
        return {name for name in self.rooms if used & self.parts_of(name)}

    def joined_rooms_of(self, part):
        """The names of the joined rooms that have this room as a part."""
        return [name for name, room in self.rooms.items()
                if part in room.parts]

    def check_hours(self, start, end):
        """Every command that puts a booking to a time must call this."""
        if not self.hours.contain(start, end):
            raise Refused("outside_hours")

    def check_blocks(self, wanted):
        """Every command that gives a booking a time must call this."""
        if any(overlaps(wanted, *time)
               for time in self.block_times(wanted.room)):
            raise Refused("blocked")

    def check_quota(self, wanted, moving=None):
        """Every command that gives a booking a time must call this."""
        quota = self.quotas.get(wanted.person)
        if quota is None:
            return
        others = [b for number, b in self.bookings.items()
                  if number != moving and b.person == wanted.person
                  and week_of(b.start) == week_of(wanted.start)]
        if total_minutes([*others, wanted]) > quota:
            raise Refused("over_quota")

    def check_place(self, wanted, moving=None):
        """All rules for giving a booking its place and time.

        The room must be known to exist. `moving` is the number of the booking
        that gets the place, whose old time is no obstacle.
        """
        self.check_not_past(wanted.start)
        room = self.rooms[wanted.room]
        if not room.seats_enough(wanted.people):
            raise Refused("too_small")
        self.check_hours(wanted.start, wanted.end)
        self.check_blocks(wanted)
        self.check_quota(wanted, moving)
        if any(overlaps(wanted, *time)
               for time in self.taken_times(wanted.room, moving)):
            raise Refused("taken")

    def check_placed(self, numbers):
        """Check bookings already put in place, also against one another.

        Refused with the error that is first in the error order among those
        of all these bookings.
        """
        errors = []
        for number in numbers:
            try:
                self.check_place(self.bookings[number], moving=number)
            except Refused as refusal:
                errors.append(refusal.code)
        if errors:
            raise Refused(min(errors, key=PLACE_ERRORS.index))

    def block_times(self, room):
        """The (start, end) times that blocks close the room for.

        Those are the blocks of all rooms in its way, each with its gap.
        """
        closing = in_rooms(self.blocks, self.rooms_in_way(room))
        return [self.with_gap(room, b) for _, b in closing]

    def with_gap(self, room, entry):
        """The (start, end) that a booking or block keeps this room free of.

        Its own time and, on both sides, the larger gap of the two rooms.
        """
        gap = max(self.rooms[room].gap, self.rooms[entry.room].gap)
        return entry.start - gap, entry.end + gap

    def taken_times(self, room, moving=None):
        """The times that the bookings of rooms in the way take."""
        in_way = self.bookings_in_way(room)
        return [self.with_gap(room, b) for n, b in in_way if n != moving]

    def free_times(self, room, day):
        """The longest stretches of a day in which any booking is accepted.

        Every rule on the time of a booking must show here, as in check_place.
        """
        opening, closing = self.hours.on(day)
        past = (0, self.now)
        closed = [past, *self.taken_times(room), *self.block_times(room)]
        return stretches_between(opening, closing, closed)

    def earliest_start(self, room, day, minutes):
        """When that day the room is first free so long, or None if never."""
        return next((start for start, end in self.free_times(room, day)
                     if end - start >= minutes), None)

    def find_booking(self, number):
        return look_up(self.bookings, number, "unknown_booking")

    def find_unstarted_booking(self, number):
        """The booking with that number, if it can still be changed."""
        booking = self.find_booking(number)
        self.check_not_past(booking.start)
        return booking

    def find_waiting(self, number):
        return look_up(self.waiting, number, "unknown_waiting")

    def find_block(self, number):
        return look_up(self.blocks, number, "unknown_block")

    def find_series(self, series):
        """The numbers of the series' bookings that have not started."""
        found = [number for number, b in self.bookings.items()
                 if b.series is not None and b.series == series
                 and not self.before_now(b.start)]
        if not found:
            raise Refused("unknown_series")
        return found

    def minutes_booked(self, placed):
        """All minutes booked by the persons of the placed bookings.

        Every command that gives bookings a place and time answers this.
        """
        persons = {booking.person for booking in placed}
        return total_minutes(
            b for b in self.bookings.values() if b.person in persons)

    def minutes_used(self, room, week):
        """How long the room is booked that week, alone or in a joined room."""
        return total_minutes(
            b for b in self.bookings.values()
            if week_of(b.start) == week
            and (b.room == room or room in self.rooms[b.room].parts))

    def by_size(self, names):
        """The names in the order every list of rooms has."""
        return sorted(names, key=lambda name: (-self.rooms[name].seats, name))

    def rooms_for(self, people):
        """The names of the rooms with enough seats, in the rooms order."""
        return self.by_size(name for name, room in self.rooms.items()
                            if room.seats_enough(people))

    def bookings_in(self, room):
        """The (number, Booking) pairs of one room."""
        return in_room(self.bookings, room)

    def bookings_in_way(self, room):
        """The (number, Booking) pairs of all rooms in this room's way."""
        return in_rooms(self.bookings, self.rooms_in_way(room))


def look_up(numbered, number, error):
    """The entry with that number; refused with the error if there is none."""
    # Only numbers can be looked up; lists and objects cannot be dict keys.
    if not isinstance(number, (int, float)) or number not in numbered:
        raise Refused(error)
    return numbered[number]


def add_room(system, command):
    name = new_room_name(command["room"])
    seats = whole_number(command["seats"], at_least=1)
    if name in system.rooms:
        raise Refused("exists")
    system.rooms[name] = Room(seats)
    return {}


def different_parts(system, parts):
    """The names of the parts of a new joined room, each once, or refuse."""
    if not isinstance(parts, list):
        raise Refused("bad_value")
    names = tuple(dict.fromkeys(parts))
    if len(names) < 2 or any(map(system.is_joined, names)):
        raise Refused("bad_value")
    return names


def join(system, command):
    name = new_room_name(command["room"])
    parts = different_parts(system, command["parts"])
    for part in parts:
        system.check_room(part)
    if name in system.rooms:
        raise Refused("exists")
    seats = sum(system.rooms[part].seats for part in parts)
    system.rooms[name] = Room(seats, parts=parts)
    return {}


def drop_with_all_kept(system, room):
    """Remove a room and all that is kept for it."""
    for number, _ in system.bookings_in(room):
        system.end_booking(number)
    for numbered in (system.waiting, system.blocks):
        drop_room(numbered, room)
    del system.rooms[room]


def remove_room(system, command):
    room = command["room"]
    system.check_room(room)
    for name in [room, *system.joined_rooms_of(room)]:
        drop_with_all_kept(system, name)
    return {}


def booking_times(command):
    start = whole_number(command["start"], at_least=0)
    end = whole_number(command["end"], at_least=start + 1)
    return start, end


def wanted_booking(command):
    """The booking a command asks for; its room is not yet looked up."""
    start, end = booking_times(command)
    people = whole_number(command.get("people", 1), at_least=1)
    return Booking(command["room"], start, end, command["person"], people)


def add_booking(system, wanted):
    """Make a new booking, if the rules allow it, and return its number."""
    system.check_place(wanted)
    system.last_booking += 1
    system.put_booking(system.last_booking, wanted)
    return system.last_booking


def book(system, command):
    wanted = wanted_booking(command)
    system.check_room(wanted.room)
    try:
        number = add_booking(system, wanted)
    except Refused as refusal:
        if refusal.code != "taken" or command.get("wait") is not True:
            raise
        return {"waiting": system.add_waiting(wanted)}
    return {"booking": number, "minutes": system.minutes_booked([wanted])}


def repetitions(first, every, times):
    """The booking and its repeats, `every` days apart, in order of time."""
    for index in range(times):
        shift = index * every * MINUTES_PER_DAY
        yield first._replace(start=first.start + shift, end=first.end + shift)


def book_series(system, command):
    first = wanted_booking(command)
    every = whole_number(command["every"], at_least=1)
    times = whole_number(command["times"], at_least=1)
    system.check_room(first.room)
    series = system.last_series + 1
    first = first._replace(series=series)
    with system.all_or_nothing():
        numbers = [add_booking(system, wanted)
                   for wanted in repetitions(first, every, times)]
    system.last_series = series
    return {"series": series, "bookings": numbers,
            "minutes": system.minutes_booked([first])}


def move(system, command):
    start, end = booking_times(command)
    room = command["room"]
    system.check_room(room)
    number = command["booking"]
    old = system.find_unstarted_booking(number)
    wanted = old._replace(room=room, start=start, end=end)
    system.check_place(wanted, moving=number)
    system.put_booking(number, wanted)
    return {"minutes": system.minutes_booked([wanted])}


def in_place_of(booking, other):
    """The booking with the room and time of the other one."""
    return booking._replace(
        room=other.room, start=other.start, end=other.end)


def swap(system, command):
    first, second = command["first"], command["second"]
    # Other values are no booking numbers, so they are unknown_booking.
    if isinstance(first, (int, float)) and first == second:
        raise Refused("bad_value")
    one = system.find_booking(first)
    two = system.find_booking(second)
    for booking in (one, two):
        system.check_not_past(booking.start)
    swapped = {first: in_place_of(one, two), second: in_place_of(two, one)}
    with system.all_or_nothing():
        for number, booking in swapped.items():
            system.put_booking(number, booking)
        system.check_placed(swapped)
    return {"minutes": system.minutes_booked(swapped.values())}


def cancel(system, command):
    number = command["booking"]
    system.find_unstarted_booking(number)
    system.end_booking(number)
    return {}


def confirm(system, command):
    number = command["booking"]
    system.find_unstarted_booking(number)
    system.confirm_booking(number)
    return {}


def cancel_series(system, command):
    found = system.find_series(command["series"])
    for number in found:
        system.end_booking(number)
    return {"cancelled": len(found)}


def cancel_waiting(system, command):
    number = command["waiting"]
    system.find_waiting(number)
    del system.waiting[number]
    return {}


def block(system, command):
    start, end = booking_times(command)
    room = command["room"]
    system.check_room(room)
    system.check_not_past(start)
    for number, booking in system.bookings_in_way(room):
        if (overlaps(booking, start, end)
                and not system.before_now(booking.start)):
            system.end_booking(number)
    system.last_block += 1
    system.blocks[system.last_block] = Block(room, start, end)
    return {"block": system.last_block}


def unblock(system, command):
    number = command["block"]
    system.find_block(number)
    del system.blocks[number]
    return {}


def entry_of(kind, number, booking):
    """One booking or waiting request, as a list in an answer shows it."""
    return {kind: number, "start": booking.start, "end": booking.end,
            "person": booking.person, "people": booking.people}


def bookings(system, command):
    room = command["room"]
    system.check_room(room)
    in_order = sorted(system.bookings_in(room), key=lambda pair: pair[1].start)
    return {"bookings": [entry_of("booking", n, b) for n, b in in_order]}


def plan(system, command):
    day = asked_day(system, command)
    rank = {name: place
            for place, name in enumerate(system.by_size(system.rooms))}
    in_order = sorted(
        (pair for pair in system.bookings.items()
         if day_of(pair[1].start) == day),
        key=lambda pair: (pair[1].start, rank[pair[1].room]))
    return {"bookings": [
        {**entry_of("booking", n, b), "room": b.room, "confirmed": b.confirmed}
        for n, b in in_order]}


def waiting(system, command):
    room = command["room"]
    system.check_room(room)
    highest_first = sorted(in_room(system.waiting, room), reverse=True)
    return {"waiting": [entry_of("waiting", n, wanted)
                        for n, wanted in highest_first]}


def blocks(system, command):
    room = command["room"]
    system.check_room(room)
    highest_first = sorted(in_room(system.blocks, room), reverse=True)
    return {"blocks": [{"block": n, "start": b.start, "end": b.end}
                       for n, b in highest_first]}


def rooms(system, command):
    return {"rooms": [
        {"room": name, "seats": system.rooms[name].seats}
        for name in system.by_size(system.rooms)
    ]}


def messages(system, command):
    return {"messages": [message._asdict()
                         for person, message in system.messages
                         if person == command["person"]]}


def rename_person(system, command):
    system.rename_person(command["person"], command["name"])
    return {}


def usage(system, command):
    week = asked_week(system, command)
    return {"rooms": [
        {"room": name, "minutes": system.minutes_used(name, week)}
        for name in system.by_size(system.rooms)
    ]}


def asked_number(command, field, present):
    """A day or week field; without it, the present one."""
    return whole_number(command.get(field, present), at_least=0)


def asked_day(system, command):
    return asked_number(command, "day", day_of(system.now))


def asked_week(system, command):
    return asked_number(command, "week", week_of(system.now))


def free(system, command):
    day = asked_day(system, command)
    room = command["room"]
    system.check_room(room)
    return {"free": [{"start": start, "end": end}
                     for start, end in system.free_times(room, day)]}


def find(system, command):
    people = whole_number(command["people"], at_least=1)
    minutes = whole_number(command["minutes"], at_least=1)
    day = asked_day(system, command)
    starts = {name: system.earliest_start(name, day, minutes)
              for name in system.rooms_for(people)}
    possible = [name for name, start in starts.items() if start is not None]
    if not possible:
        raise Refused("nothing_free")
    room = min(possible, key=starts.get)  # of equal starts, the first
    return {"room": room, "start": starts[room]}


def now(system, command):
    system.advance_to(whole_number(command["time"], at_least=system.now))
    return {}


def set_hours(system, command):
    opening = whole_number(command["open"], at_least=0)
    closing = whole_number(
        command["close"], at_least=opening + 1, at_most=MINUTES_PER_DAY)
    before = system.hours
    system.hours = Hours(opening, closing)
    return {"before": before._asdict()}


def set_gap(system, command):
    gap = whole_number(command["minutes"], at_least=0)
    name = command["room"]
    system.check_room(name)
    before = system.rooms[name].gap
    system.rooms[name] = system.rooms[name]._replace(gap=gap)
    return {"before": before}


def set_confirm(system, command):
    before = system.confirm_minutes
    system.confirm_minutes = whole_number_or_none(
        command["minutes"], at_least=1)
    return {"before": before}


def set_quota(system, command):
    quota = whole_number_or_none(command["minutes"], at_least=0)
    person = command["person"]
    before = system.quotas.get(person)
    system.quotas[person] = quota
    return {"before": before}


class Command(NamedTuple):
    run: Callable
    # For a command that only reads: the field of its answer holding a list.
    listed: Optional[str] = None


COMMANDS = {
    "add_room": Command(add_room),
    "join": Command(join),
    "remove_room": Command(remove_room),
    "book": Command(book),
    "cancel": Command(cancel),
    "confirm": Command(confirm),
    "book_series": Command(book_series),
    "cancel_series": Command(cancel_series),
    "move": Command(move),
    "swap": Command(swap),
    "cancel_waiting": Command(cancel_waiting),
    "waiting": Command(waiting, listed="waiting"),
    "bookings": Command(bookings, listed="bookings"),
    "rooms": Command(rooms, listed="rooms"),
    "plan": Command(plan, listed="bookings"),
    "free": Command(free, listed="free"),
    "messages": Command(messages, listed="messages"),
    "usage": Command(usage, listed="rooms"),
    "find": Command(find),
    "set_hours": Command(set_hours),
    "set_gap": Command(set_gap),
    "set_quota": Command(set_quota),
    "set_confirm": Command(set_confirm),
    "block": Command(block),
    "unblock": Command(unblock),
    "blocks": Command(blocks, listed="blocks"),
    "now": Command(now),
    "rename_person": Command(rename_person),
}


def find_command(name):
    if not isinstance(name, str) or name not in COMMANDS:
        raise Refused("unknown_command")
    return COMMANDS[name]


def list_limit(command, listed):
    """How many entries of the list are wanted; None means all."""
    if listed is None or "first" not in command:
        return None
    return whole_number(command["first"], at_least=1)


def carry_out(system, command):
    entry = find_command(command.get("do"))
    limit = list_limit(command, entry.listed)
    fields = entry.run(system, command)  # a refused command ends here
    system.try_waiting()  # after the answer is made, so it does not show
    system.send_messages()
    if limit is not None:
        fields[entry.listed] = fields[entry.listed][:limit]
    return fields


def answer(system, command):
    """Carry out one command and return the answer to it."""
    try:
        return {"ok": True, **carry_out(system, command)}
    except Refused as refusal:
        return {"ok": False, "error": refusal.code}
