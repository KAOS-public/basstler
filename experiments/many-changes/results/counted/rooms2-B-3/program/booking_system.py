"""The rooms and bookings, and the commands that act on them.

Each command checks in the order of the errors: bad_value, unknown_room,
unknown_booking, unknown_series, unknown_waiting, unknown_block, exists,
past, too_small, outside_hours, blocked, over_quota, taken, nothing_free.
"""

from dataclasses import dataclass, replace

from blocks import Block
from entry import Entry
from messages import Messages
from numbered import NumberedList
from values import (MINUTES_PER_DAY, MINUTES_PER_WEEK, Refused, hours_span,
                    new_room_name, number_or_none, number_or_present,
                    people_count, time_span, whole_number)
from waiting import WaitingRequest


@dataclass
class Room:
    name: str
    seats: int
    gap: int = 0  # minutes that must lie between two bookings
    parts: tuple = ()  # for a joined room, the names of its rooms

    def footprint(self):
        """The names of the single rooms that using this room takes up."""
        return set(self.parts) or {self.name}

    def in_way_of(self, other):
        return not self.footprint().isdisjoint(other.footprint())

    def counts_for(self):
        """The names of the rooms whose usage a booking of this room is."""
        return {self.name, *self.parts}

    def holds(self, people):
        return people <= self.seats

    def listing(self):
        return {"room": self.name, "seats": self.seats}


def in_list_order(rooms):
    """The rooms in the order of every list: most seats first, then name."""
    return sorted(rooms, key=lambda r: (-r.seats, r.name))


def room_listings(rooms, listing=Room.listing):
    """The list of rooms as every answer gives it, each shown by `listing`."""
    return [listing(r) for r in in_list_order(rooms)]


def repeated(start, end, every, times):
    """The span and its repeats every `every` days, in the order of time."""
    for shift in range(0, times * every, every):
        offset = shift * MINUTES_PER_DAY
        yield start + offset, end + offset


def in_place_of(booking, other):
    """`booking` as it would be in the room and at the time of `other`."""
    return replace(booking, room=other.room, start=other.start, end=other.end)


def total_length(bookings):
    return sum(b.length() for b in bookings)


def without(span, blocked):
    """The parts of `span` outside all `blocked` spans, earliest first."""
    start, end = span
    parts = []
    for blocked_start, blocked_end in sorted(blocked):
        parts.append((start, min(blocked_start, end)))
        start = max(start, blocked_end)
    parts.append((start, end))
    return [(s, e) for s, e in parts if s < e]


@dataclass
class Hours:
    """The opening hours of every day, in minutes from its beginning."""

    opening: int = 0
    closing: int = MINUTES_PER_DAY

    def window(self, day):
        """The span of time that is open on `day`."""
        day_start = day * MINUTES_PER_DAY
        return day_start + self.opening, day_start + self.closing

    def contain(self, start, end):
        """Whether the span lies within the hours of one day."""
        opening, closing = self.window(start // MINUTES_PER_DAY)
        return opening <= start and end <= closing

    def listing(self):
        return {"open": self.opening, "close": self.closing}


@dataclass
class Booking(Entry):
    series: int = None  # the number of its series, if it is part of one
    confirmed: bool = False

    def place(self):
        """Where and when it is; a new place must be confirmed again."""
        return self.room, self.start, self.end

    def length(self):
        return self.end - self.start

    def day(self):
        return self.start // MINUTES_PER_DAY

    def week(self):
        return self.start // MINUTES_PER_WEEK

    def listing(self):
        return self.listing_as("booking")

    def plan_listing(self):
        """As the plan gives it, which is not of one room only."""
        return {**self.listing(), "room": self.room,
                "confirmed": self.confirmed}


class BookingSystem:
    def __init__(self):
        self.present = 0  # the present time
        self.rooms = {}  # name -> Room
        self.bookings = {}
        self.last_number = 0
        self.last_series = 0
        self.hours = Hours()
        self.quotas = {}  # person -> minutes per week, None for no limit
        # How long before its start a booking must be confirmed, or None.
        self.confirm_minutes = None
        self.messages = Messages()
        self.waiting = NumberedList(WaitingRequest, "unknown_waiting")
        self.blocks = NumberedList(Block, "unknown_block")
        self.commands = {
            "add_room": self.add_room,
            "join": self.join,
            "remove_room": self.remove_room,
            "book": self.book,
            "cancel": self.cancel,
            "bookings": self.list_bookings,
            "rooms": self.list_rooms,
            "set_hours": self.set_hours,
            "move": self.move,
            "swap": self.swap,
            "set_gap": self.set_gap,
            "set_quota": self.set_quota,
            "rename_person": self.rename_person,
            "confirm": self.confirm,
            "set_confirm": self.set_confirm,
            "free": self.list_free,
            "find": self.find,
            "usage": self.list_usage,
            "plan": self.list_plan,
            "messages": self.list_messages,
            "book_series": self.book_series,
            "cancel_series": self.cancel_series,
            "waiting": self.list_waiting,
            "cancel_waiting": self.cancel_waiting,
            "block": self.block,
            "unblock": self.unblock,
            "blocks": self.list_blocks,
            "now": self.set_present,
        }
        # Commands that only read and answer with a list: the list's field.
        self.list_fields = {"bookings": "bookings", "rooms": "rooms",
                            "free": "free", "messages": "messages",
                            "waiting": "waiting", "blocks": "blocks",
                            "usage": "rooms", "plan": "bookings"}

    def answer(self, command):
        try:
            fields = self.run(command)
            self.try_waiting()
            self.messages.send()
        except Refused as refusal:
            return {"ok": False, "error": refusal.code}
        return {"ok": True, **fields}

    def run(self, command):
        name = command.get("do")
        if not isinstance(name, str) or name not in self.commands:
            raise Refused("unknown_command")
        if name in self.list_fields:
            return self.run_listing(name, command)
        return self.commands[name](command)

    def run_listing(self, name, command):
        """Run a listing command and cut its list to the `first` entries."""
        first = None
        if "first" in command:
            first = whole_number(command["first"], at_least=1)
        fields = self.commands[name](command)
        field = self.list_fields[name]
        return {**fields, field: fields[field][:first]}

    def add_room(self, command):
        name = new_room_name(command["room"])
        seats = whole_number(command["seats"], at_least=1)
        self.put_new_room(Room(name, seats))
        return {}

    def join(self, command):
        name = new_room_name(command["room"])
        parts = self.joinable_rooms(command["parts"])
        self.put_new_room(Room(name, sum(r.seats for r in parts),
                               parts=tuple(r.name for r in parts)))
        return {}

    def remove_room(self, command):
        room = self.existing_room(command["room"])
        for gone in [room, *self.joined_rooms_of(room.name)]:
            self.end_room(gone.name)
        return {}

    def book(self, command):
        start, end = time_span(command)
        people = people_count(command)
        room = self.existing_room(command["room"])
        try:
            placed = self.book_all(room, [(start, end)], command["person"],
                                   people)
        except Refused as refusal:
            if refusal.code != "taken" or command.get("wait") is not True:
                raise
            request = self.waiting.add(room.name, start, end,
                                       command["person"], people)
            return {"waiting": request.number}
        return {"booking": placed[0].number, **self.booked_minutes(placed)}

    def book_series(self, command):
        start, end = time_span(command)
        people = people_count(command)
        every = whole_number(command["every"], at_least=1)
        times = whole_number(command["times"], at_least=1)
        room = self.existing_room(command["room"])
        series = self.last_series + 1
        placed = self.book_all(room, repeated(start, end, every, times),
                               command["person"], people, series)
        self.last_series = series
        return {"series": series, "bookings": [b.number for b in placed],
                **self.booked_minutes(placed)}

    def move(self, command):
        start, end = time_span(command)
        room = self.existing_room(command["room"])
        booking = self.existing_booking(command["booking"])
        self.require_unstarted(booking.start)
        moved = replace(booking, room=room.name, start=start, end=end)
        self.require_bookable([moved])
        self.put_booking(moved)
        return self.booked_minutes([moved])

    def swap(self, command):
        first, second = command["first"], command["second"]
        # Only numbers can name a booking; other values are unknown ones.
        if isinstance(first, (int, float)) and first == second:
            raise Refused("bad_value")
        one = self.existing_booking(first)
        other = self.existing_booking(second)
        swapped = [in_place_of(one, other), in_place_of(other, one)]
        # A started booking is refused too: the other would get its start.
        self.require_bookable(swapped)
        for booking in swapped:
            self.put_booking(booking)
        return self.booked_minutes(swapped)

    def cancel(self, command):
        booking = self.existing_booking(command["booking"])
        self.require_unstarted(booking.start)
        self.drop_booking(booking)
        return {}

    def confirm(self, command):
        booking = self.existing_booking(command["booking"])
        self.require_unstarted(booking.start)
        booking.confirmed = True
        return {}

    def cancel_series(self, command):
        bookings = self.existing_series(command["series"])
        for booking in bookings:
            self.drop_booking(booking)
        return {"cancelled": len(bookings)}

    def cancel_waiting(self, command):
        self.waiting.remove(self.waiting.existing(command["waiting"]))
        return {}

    def block(self, command):
        start, end = time_span(command)
        room = self.existing_room(command["room"])
        self.require_unstarted(start)
        block = self.blocks.add(room.name, start, end)
        for booking in self.bookings_in(*self.names_in_way(room.name)):
            if (block.crowds(booking.start, booking.end)
                    and not self.has_started(booking.start)):
                self.drop_booking(booking)
        return {"block": block.number}

    def unblock(self, command):
        self.blocks.remove(self.blocks.existing(command["block"]))
        return {}

    def list_blocks(self, command):
        room = self.existing_room(command["room"])
        return {"blocks": [b.listing()
                           for b in self.blocks.in_room(room.name)]}

    def list_waiting(self, command):
        room = self.existing_room(command["room"])
        return {"waiting": [r.listing()
                            for r in self.waiting.in_room(room.name)]}

    def list_bookings(self, command):
        room = self.existing_room(command["room"])
        in_room = sorted(self.bookings_in(room.name), key=lambda b: b.start)
        return {"bookings": [b.listing() for b in in_room]}

    def list_plan(self, command):
        day = self.asked_day(command)
        by_room = [b for room in in_list_order(self.rooms.values())
                   for b in self.bookings_in(room.name) if b.day() == day]
        # Sorting keeps the order of the rooms among equal starts.
        by_start = sorted(by_room, key=lambda b: b.start)
        return {"bookings": [b.plan_listing() for b in by_start]}

    def list_rooms(self, command):
        return {"rooms": room_listings(self.rooms.values())}

    def list_usage(self, command):
        week = self.asked_week(command)
        in_week = [b for b in self.bookings.values() if b.week() == week]

        def usage(room):
            counted = (b for b in in_week
                       if room.name in self.rooms[b.room].counts_for())
            return {"room": room.name, "minutes": total_length(counted)}

        return {"rooms": room_listings(self.rooms.values(), usage)}

    def list_free(self, command):
        day = self.asked_day(command)
        room = self.existing_room(command["room"])
        return {"free": [{"start": start, "end": end}
                         for start, end in self.free_spans(room, day)]}

    def find(self, command):
        people = whole_number(command["people"], at_least=1)
        minutes = whole_number(command["minutes"], at_least=1)
        day = self.asked_day(command)
        # In the order of the room lists, which `min` keeps among equals.
        openings = [(start, room.name)
                    for room in in_list_order(self.rooms.values())
                    if room.holds(people)
                    for start, end in self.free_spans(room, day)
                    if end - start >= minutes]
        if not openings:
            raise Refused("nothing_free")
        start, name = min(openings, key=lambda opening: opening[0])
        return {"room": name, "start": start}

    def list_messages(self, command):
        return {"messages": self.messages.of(command["person"])}

    def set_present(self, command):
        self.present = whole_number(command["time"], at_least=self.present)
        for request in self.waiting.in_order():
            if self.has_started(request.start):
                self.waiting.remove(request)
        self.cancel_unconfirmed()
        return {}

    def set_hours(self, command):
        opening, closing = hours_span(command)
        before = self.hours.listing()
        self.hours = Hours(opening, closing)
        return {"before": before}

    def set_gap(self, command):
        gap = whole_number(command["minutes"], at_least=0)
        room = self.existing_room(command["room"])
        before, room.gap = room.gap, gap
        return {"before": before}

    def set_quota(self, command):
        minutes = number_or_none(command["minutes"], at_least=0)
        person = command["person"]
        before = self.quotas.get(person)
        self.quotas[person] = minutes
        return {"before": before}

    def rename_person(self, command):
        old, new = command["person"], command["name"]
        self.rename_entries(old, new)
        self.rename_quota(old, new)
        self.messages.rename(old, new)
        return {}

    def rename_entries(self, old, new):
        """Give the bookings and waiting requests of `old` to `new`."""
        # Not through `put_booking`: nothing moves and nobody hears of it.
        for entry in [*self.bookings.values(), *self.waiting.in_order()]:
            if entry.person == old:
                entry.person = new

    def rename_quota(self, old, new):
        """The quota of `new` stays; only without one it gets that of `old`."""
        quota = self.quotas.pop(old, None)
        if self.quotas.get(new) is None:
            self.quotas[new] = quota

    def set_confirm(self, command):
        minutes = number_or_none(command["minutes"], at_least=1)
        before, self.confirm_minutes = self.confirm_minutes, minutes
        return {"before": before}

    def book_all(self, room, spans, person, people, series=None):
        """Book `room` for all `spans`, in their order, or for none of them."""
        planned = []
        for start, end in spans:
            number = self.last_number + len(planned) + 1
            wanted = Booking(number, room.name, start, end, person, people,
                             series)
            self.require_bookable([wanted], planned)
            planned.append(wanted)
        for booking in planned:
            self.put_booking(booking)
        self.last_number += len(planned)
        return planned

    def try_waiting(self):
        """Book, in their order, the waiting requests that now can be."""
        for request in self.waiting.in_order():
            try:
                self.book_all(self.rooms[request.room],
                              [(request.start, request.end)],
                              request.person, request.people)
            except Refused:
                continue
            self.waiting.remove(request)

    def put_booking(self, booking):
        """Make the booking, or move the one that has its number."""
        old = self.bookings.get(booking.number)
        if old and old.place() != booking.place():
            booking.confirmed = False
        kind = "moved" if old else "booked"
        self.bookings[booking.number] = booking
        self.messages.note(kind, booking)

    def drop_booking(self, booking):
        """End the booking; of a started one its person hears nothing."""
        del self.bookings[booking.number]
        if not self.has_started(booking.start):
            self.messages.note("cancelled", booking)

    def cancel_unconfirmed(self):
        """End the unconfirmed bookings that are about to start."""
        if self.confirm_minutes is None:
            return
        deadline = self.present + self.confirm_minutes
        for booking in list(self.bookings.values()):
            if (not booking.confirmed and booking.start < deadline
                    and not self.has_started(booking.start)):
                self.drop_booking(booking)

    def has_started(self, start):
        """Whether what starts at `start` started before the present time."""
        return start < self.present

    def require_unstarted(self, start):
        if self.has_started(start):
            raise Refused("past")

    def asked_day(self, command):
        return number_or_present(command, "day",
                                 self.present // MINUTES_PER_DAY)

    def asked_week(self, command):
        return number_or_present(command, "week",
                                 self.present // MINUTES_PER_WEEK)

    def put_new_room(self, room):
        if room.name in self.rooms:
            raise Refused("exists")
        self.rooms[room.name] = room

    def joinable_rooms(self, names):
        """The rooms to join: at least two, none of them a joined one."""
        names = list(dict.fromkeys(names))  # each once, in the given order
        joined = any(n in self.rooms and self.rooms[n].parts for n in names)
        if len(names) < 2 or joined:
            raise Refused("bad_value")
        return [self.existing_room(n) for n in names]

    def joined_rooms_of(self, name):
        return [r for r in self.rooms.values() if name in r.parts]

    def end_room(self, name):
        """End the room and all that belongs to it."""
        for booking in self.bookings_in(name):
            self.drop_booking(booking)
        self.waiting.remove_room(name)
        self.blocks.remove_room(name)
        del self.rooms[name]

    def names_in_way(self, name):
        """The names of the rooms in the way of room `name`, itself too."""
        room = self.rooms[name]
        return [r.name for r in self.rooms.values() if r.in_way_of(room)]

    def blocks_in_way(self, name):
        return [b for other in self.names_in_way(name)
                for b in self.blocks.in_room(other)]

    def gap_between(self, one, other):
        """The gap to keep between what two rooms in the way hold."""
        return max(self.rooms[one].gap, self.rooms[other].gap)

    def too_close(self, wanted, obstacle):
        """Whether `wanted` overlaps the booking or block or its gap."""
        gap = self.gap_between(wanted.room, obstacle.room)
        return obstacle.crowds(wanted.start, wanted.end, gap)

    def existing_room(self, name):
        if name not in self.rooms:
            raise Refused("unknown_room")
        return self.rooms[name]

    def booked_minutes(self, placed):
        """The `minutes` field: all that the persons of `placed` have booked."""
        persons = {b.person for b in placed}
        return {"minutes": total_length(b for b in self.bookings.values()
                                        if b.person in persons)}

    def require_bookable(self, wanted, planned=()):
        """Refuse to put bookings where they must not be.

        `wanted` are the bookings as they would be, placed all at once; one
        with the number of an existing booking is that one in a new place.
        `planned` are bookings that the command is about to make before them.
        Each rule is checked for all of `wanted` before the next rule, so
        the error is the first in the order of the errors.
        """
        afterwards = {b.number: b for b in
                      [*self.bookings.values(), *planned, *wanted]}.values()
        for booking in wanted:
            self.require_unstarted(booking.start)
        for require in (self.require_seats, self.require_open,
                        self.require_unblocked):
            for booking in wanted:
                require(booking)
        for require in (self.require_quota, self.require_free):
            for booking in wanted:
                require(booking, afterwards)

    def free_spans(self, room, day):
        """The longest spans of `day` in which `room` can be booked.

        It follows the rules of `require_bookable` that are not about people.
        """
        obstacles = [*self.bookings_in(*self.names_in_way(room.name)),
                     *self.blocks_in_way(room.name)]
        blocked = [o.blocked_span(self.gap_between(room.name, o.room))
                   for o in obstacles]
        blocked.append((0, self.present))  # nothing can start before now
        return without(self.hours.window(day), blocked)

    def require_seats(self, wanted):
        if not self.rooms[wanted.room].holds(wanted.people):
            raise Refused("too_small")

    def require_open(self, wanted):
        if not self.hours.contain(wanted.start, wanted.end):
            raise Refused("outside_hours")

    def require_unblocked(self, wanted):
        if any(self.too_close(wanted, b)
               for b in self.blocks_in_way(wanted.room)):
            raise Refused("blocked")

    def existing_booking(self, number):
        # Any JSON value may arrive here, also an unhashable one.
        if not isinstance(number, (int, float)) or number not in self.bookings:
            raise Refused("unknown_booking")
        return self.bookings[number]

    def existing_series(self, number):
        """The bookings of the series not yet started, at least one."""
        # Without the type check, None would find the bookings of no series.
        found = [b for b in self.bookings.values()
                 if isinstance(number, (int, float)) and b.series == number
                 and not self.has_started(b.start)]
        if not found:
            raise Refused("unknown_series")
        return found

    def bookings_in(self, *rooms):
        return [b for b in self.bookings.values() if b.room in rooms]

    def require_quota(self, wanted, afterwards):
        quota = self.quotas.get(wanted.person)
        if quota is None:
            return
        same_week = [b for b in afterwards
                     if b.person == wanted.person and b.week() == wanted.week()]
        if total_length(same_week) > quota:
            raise Refused("over_quota")

    def require_free(self, wanted, afterwards):
        rooms = self.names_in_way(wanted.room)
        if any(self.too_close(wanted, b)
               for b in afterwards
               if b.room in rooms and b.number != wanted.number):
            raise Refused("taken")
