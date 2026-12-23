"""Everything the program remembers, kept in memory."""

from contextlib import contextmanager
from dataclasses import dataclass, replace

DAY = 1440  # minutes
WEEK = 7 * DAY


@dataclass
class Room:
    seats: int
    gap: int = 0  # minutes that must lie free between two bookings
    parts: frozenset = frozenset()  # of a joined room, the names of the rooms it consists of


@dataclass
class Block:
    """A time for which a room is closed, under its number."""
    number: int
    room: str
    start: int
    end: int

    @property
    def minutes(self):
        """How long it lasts."""
        return self.end - self.start

    def is_closer_than(self, gap, start, end):
        """Whether fewer than `gap` minutes lie between this and that time; with gap 0, whether they overlap."""
        return self.start < end + gap and start < self.end + gap


@dataclass
class Booking(Block):
    """A room taken for some time, as a block is, but by and for persons."""
    person: str
    people: int
    confirmed: bool = False  # for its present place and time

    @property
    def place(self):
        """The room and time it has."""
        return self.room, self.start, self.end


class Store:
    def __init__(self):
        self.rooms = {}  # name -> Room
        self.bookings = {}  # number -> Booking; see `change_bookings` and `tentative`
        self.messages = []  # pairs of person and message, of all persons, in the order in which they were sent
        self.last_booking = 0  # the highest number a booking was ever given
        self.waiting = {}  # number -> the Booking asked for, its `number` that of the request; lowest number first
        self.last_waiting = 0  # the highest number a waiting request was ever given
        self.blocks = {}  # number -> Block; those that have not ended
        self.last_block = 0  # the highest number a block was ever given
        self.series = {}  # number -> numbers of its bookings; never removed, so its size is the last number
        self.quotas = {}  # person -> minutes a week; None or no entry means no limit
        self.now = 0  # the present time, in minutes
        self.confirm_within = None  # unconfirmed bookings starting sooner than this end at `now`; None: none do
        self.hours = {"open": 0, "close": DAY}  # minutes of every day

    def sorted_rooms(self, names):
        """The order of every list of rooms in an answer: most seats first, then by name."""
        return sorted(names, key=self.room_rank)

    def room_rank(self, name):
        """The sort key of a room in that order."""
        return -self.rooms[name].seats, name

    def is_past(self, time):
        """Whether the time is before the present one."""
        return time < self.now

    def pass_time(self, now):
        """Makes `now` the present time. Waiting requests that start before it end, without a message, and
        bookings not confirmed in time are cancelled.
        """
        self.now = now
        self.waiting = {number: w for number, w in self.waiting.items() if not self.is_past(w.start)}
        self.cancel_unconfirmed()

    def cancel_unconfirmed(self):
        """Cancels the bookings not yet started that need to be confirmed by now and are not."""
        if self.confirm_within is None:
            return
        latest = self.now + self.confirm_within
        self.change_bookings(ended=[b.number for b in self.bookings.values()
                                    if not b.confirmed and not self.is_past(b.start) and b.start < latest])

    def parts_of(self, name):
        """The rooms that are used by whoever uses this one: its parts if it is joined, else itself."""
        return self.rooms[name].parts or {name}

    def in_way(self, one, other):
        """Whether the two rooms are in each other's way: they use a room in common."""
        return not self.parts_of(one).isdisjoint(self.parts_of(other))

    def is_too_close(self, room, other, start, end):
        """Whether a booking of `room` from `start` to `end` does not keep the gap from `other`, a booking or block
        of a room in its way: the larger gap of the two rooms.
        """
        return other.is_closer_than(max(self.rooms[room].gap, self.rooms[other.room].gap), start, end)

    def remove_room(self, name):
        """Forgets the room, and every joined room it is a part of, with all that belongs to them.
        Whatever a room gets to own later must end here too.
        """
        gone = {name} | {other for other, room in self.rooms.items() if name in room.parts}
        theirs = [b for b in self.bookings.values() if b.room in gone]
        self.change_bookings(ended=[b.number for b in theirs if not self.is_past(b.start)],
                             dropped=[b.number for b in theirs if self.is_past(b.start)])
        self.waiting = {number: w for number, w in self.waiting.items() if w.room not in gone}
        self.blocks = {number: b for number, b in self.blocks.items() if b.room not in gone}
        for room in gone:
            del self.rooms[room]

    def bookings_in(self, room):
        """The bookings of exactly this room; for what is in its way see `bookings_in_way`."""
        return [b for b in self.bookings.values() if b.room == room]

    def bookings_in_way(self, room):
        return [b for b in self.bookings.values() if self.in_way(room, b.room)]

    def add_block(self, room, start, end):
        """Keeps a new block and gives its number. It leaves the bookings as they are."""
        self.last_block += 1
        self.blocks[self.last_block] = Block(self.last_block, room, start, end)
        return self.last_block

    def blocks_in(self, room):
        """The blocks of exactly this room; for what is in its way see `blocks_in_way`."""
        return [b for b in self.blocks.values() if b.room == room]

    def blocks_in_way(self, room):
        return [b for b in self.blocks.values() if self.in_way(room, b.room)]

    def minutes_in_week(self, person, week, without):
        """The minutes the person has booked in that week, not counting the booking with the number `without`."""
        return sum(b.minutes for b in self.bookings.values()
                   if b.person == person and b.start // WEEK == week and b.number != without)

    def minutes_of_room(self, room, week):
        """The minutes the room is booked in that week: by its own bookings and those of joined rooms it is a part of."""
        return sum(b.minutes for b in self.bookings.values()
                   if b.start // WEEK == week and (b.room == room or room in self.rooms[b.room].parts))

    def change_bookings(self, placed=(), ended=(), dropped=()):
        """Creates or moves the bookings `placed` and ends those with the numbers `ended`, telling their persons.
        Those with the numbers `dropped` are forgotten without a message.

        A command makes all its changes in one call, so that the messages go out in the order of the numbers.
        """
        changes = [("moved" if b.number in self.bookings else "booked", b) for b in placed]
        changes += [("cancelled", self.bookings.pop(number)) for number in ended]
        self.bookings.update({b.number: self.as_kept(b) for b in placed})
        for number in dropped:
            del self.bookings[number]
        self.last_booking = max([self.last_booking, *(b.number for b in placed)])
        for kind, booking in sorted(changes, key=lambda change: change[1].number):
            self.send(kind, booking)

    def as_kept(self, booking):
        """The booking as it is to be kept: one that gets a new place or time must be confirmed again."""
        old = self.bookings.get(booking.number)
        if old and old.place != booking.place:
            return replace(booking, confirmed=False)
        return booking

    def add_waiting(self, asked):
        """Keeps the booking asked for as a waiting request and gives the number of the request."""
        self.last_waiting += 1
        self.waiting[self.last_waiting] = replace(asked, number=self.last_waiting)
        return self.last_waiting

    def waiting_in(self, room):
        return [w for w in self.waiting.values() if w.room == room]

    @contextmanager
    def tentative(self):
        """Gives a function that adds a booking, or replaces the one of its number, for the time of the block only,
        so that others are checked against it. At the end the bookings are as before; nobody is told and no number is used up.
        """
        before = dict(self.bookings)
        try:
            yield lambda booking: self.bookings.update({booking.number: booking})
        finally:
            self.bookings = before

    def send(self, kind, booking):
        self.messages.append((booking.person, {"kind": kind, "booking": booking.number, "room": booking.room,
                                               "start": booking.start, "end": booking.end}))

    def messages_of(self, person):
        """The messages sent to the person, oldest first."""
        return [message for receiver, message in self.messages if receiver == person]

    def rename_person(self, old, new):
        """Gives all that belongs to the person `old` to `new`, who may have things already; nobody is told.
        Whatever a person gets to own later must move here too.
        """
        def renamed(person):
            return new if person == old else person

        for booking in [*self.bookings.values(), *self.waiting.values()]:
            booking.person = renamed(booking.person)
        self.messages = [(renamed(person), message) for person, message in self.messages]
        self.rename_quota(old, new)

    def rename_quota(self, old, new):
        """The quota of `new` stays; only when there is none does that of `old` count."""
        quota = self.quotas.pop(old, None)
        if self.quotas.get(new) is None:
            self.quotas[new] = quota

    def minutes_of_persons(self, bookings):
        """The minutes booked altogether by the persons of these bookings, each person counted once."""
        persons = {b.person for b in bookings}
        return sum(b.minutes for b in self.bookings.values() if b.person in persons)
