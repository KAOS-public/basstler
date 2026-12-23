"""The rooms and their bookings.

Every method checks in the order in which errors take precedence, and changes
nothing until all checks have passed.
"""
from dataclasses import asdict, dataclass, field, replace
from itertools import count

from booking.blocks import Block
from booking.errors import Refused, first_of
from booking.messages import Messages
from booking.quotas import Quotas
from booking.waiting import WaitingList

DAY = 1440
WEEK = 7 * DAY


@dataclass(frozen=True)
class Booking:
    booking: int
    start: int
    end: int
    person: str
    people: int
    series: int | None = None

    @property
    def minutes(self):
        return self.end - self.start

    @property
    def week(self):
        """The week it lies in; a booking never crosses midnight."""
        return self.start // WEEK

    def listed(self):
        """The fields a list of bookings shows."""
        shown = asdict(self)
        del shown["series"]
        return shown

    def blocked(self, gap):
        """The stretch no other booking of a room with this gap may overlap."""
        return self.start - gap, self.end + gap

    def is_closer_than(self, gap, start, end):
        """Whether it overlaps start to end or leaves less than gap between."""
        blocked_from, blocked_to = self.blocked(gap)
        return start < blocked_to and blocked_from < end


@dataclass(frozen=True)
class Room:
    seats: int
    bookings: list = field(default_factory=list)
    gap: int = 0
    blocks: list = field(default_factory=list)

    def is_blocked(self, start, end):
        return any(block.overlaps(start, end) for block in self.blocks)


@dataclass(frozen=True)
class Move:
    """A booking as it is and as it shall be, with the names of the rooms."""

    old: Booking
    old_room: str
    new: Booking
    new_room: str


@dataclass(frozen=True)
class Hours:
    """The opening hours of every day, in minutes from its beginning."""

    opens: int = 0
    closes: int = DAY

    def on(self, day):
        """When the day opens and closes."""
        return day * DAY + self.opens, day * DAY + self.closes

    def contain(self, start, end):
        """Whether start to end lies within one day and within its hours."""
        opens, closes = self.on(start // DAY)
        return opens <= start and end <= closes


def uncovered(start, end, covered):
    """The stretches from start to end that no covered stretch overlaps."""
    stretches = []
    for covered_from, covered_to in [*sorted(covered), (end, end)]:
        until = min(covered_from, end)
        if start < until:
            stretches.append((start, until))
        start = max(start, covered_to)
    return stretches


def without(bookings, gone):
    """The bookings that are none of `gone`, compared as objects."""
    return [b for b in bookings if all(b is not other for other in gone)]


def check_whole(value, least):
    if type(value) is not int or value < least:
        raise Refused("bad_value")


def check_times(start, end):
    check_whole(start, 0)
    check_whole(end, start + 1)


def check_hours(opens, closes):
    check_whole(opens, 0)
    check_whole(closes, opens + 1)
    if closes > DAY:
        raise Refused("bad_value")


class Building:
    def __init__(self):
        self._rooms = {}
        self._numbers = count(1)
        self._series_numbers = count(1)
        self._block_numbers = count(1)
        self._hours = Hours()
        self._messages = Messages()
        self._quotas = Quotas()
        self._waiting = WaitingList()

    def set_hours(self, opens, closes):
        check_hours(opens, closes)
        self._hours = Hours(opens, closes)

    def set_quota(self, person, minutes):
        if minutes is not None:
            check_whole(minutes, 0)
        self._quotas.set(person, minutes)

    def add_room(self, room, seats):
        check_whole(seats, 1)
        if room in self._rooms:
            raise Refused("exists")
        self._rooms[room] = Room(seats)

    def remove_room(self, room):
        """Cancels its bookings and drops it with all that belongs to it."""
        gone = self._room(room)
        self._remove_all([(room, booking) for booking in gone.bookings])
        self._waiting.end_all_of(room)
        del self._rooms[room]

    def set_gap(self, room, minutes):
        check_whole(minutes, 0)
        self._rooms[room] = replace(self._room(room), gap=minutes)

    def rooms(self):
        return self._room_list(self._rooms)

    def book(self, room, start, end, person, people, wait):
        """("booking", its number), or ("waiting", the request's number)."""
        check_times(start, end)
        check_whole(people, 1)
        wanted = self._room(room)
        draft = Booking(None, start, end, person, people)
        try:
            self._check_placement(wanted, draft)
        except Refused as refused:
            if not wait or refused.code != "taken":
                raise
            return "waiting", self._waiting.add(room, draft)
        return "booking", self._add(room, draft)

    def book_series(self, room, start, end, person, people, every, times):
        """The series number and the booking numbers; all or nothing."""
        check_times(start, end)
        for value in (people, every, times):
            check_whole(value, 1)
        first = Booking(None, start, end, person, people)
        drafts = self._plan(self._room(room), first, every * DAY, times)
        series = next(self._series_numbers)
        return series, [self._add(room, replace(draft, series=series))
                        for draft in drafts]

    def move(self, number, room, start, end):
        check_times(start, end)
        wanted = self._room(room)
        old_room, old = self._find(number)
        moved = replace(old, start=start, end=end)
        self._relocate([Move(old, old_room, moved, room)])

    def swap(self, first, second):
        """Lets the two bookings exchange their rooms and times."""
        if first == second:
            raise Refused("bad_value")
        first_room, one = self._find(first)
        second_room, two = self._find(second)
        self._relocate([
            Move(one, first_room,
                 replace(one, start=two.start, end=two.end), second_room),
            Move(two, second_room,
                 replace(two, start=one.start, end=one.end), first_room),
        ])

    def cancel(self, number):
        self._remove(*self._find(number))

    def cancel_series(self, series):
        """Cancels what is left of the series and says how many that were."""
        left = self._left_of(series)
        self._remove_all(left)
        return len(left)

    def block(self, room, start, end):
        """Closes the room, cancels what is in the way, returns the number."""
        check_times(start, end)
        wanted = self._room(room)
        new = Block(next(self._block_numbers), start, end)
        wanted.blocks.append(new)
        self._remove_all([(room, b) for b in wanted.bookings
                          if new.overlaps(b.start, b.end)])
        return new.block

    def unblock(self, number):
        room, block = self._find_block(number)
        room.blocks.remove(block)

    def bookings(self, room):
        ordered = sorted(self._room(room).bookings, key=lambda b: b.start)
        return [b.listed() for b in ordered]

    def waiting(self, room):
        self._room(room)
        return [request.listed() for request in self._waiting.of(room)]

    def cancel_waiting(self, number):
        self._waiting.cancel(number)

    def admit_waiting(self):
        """Books each waiting request that can now be booked, by number."""
        for request in self._waiting.all():
            if self._fits(self._rooms[request.room], request.wanted):
                self._waiting.end(request)
                self._add(request.room, request.wanted)

    def messages(self, person):
        return self._messages.to(person)

    def free(self, room, day):
        """Where any booking passes the rules of _check_placement about time."""
        check_whole(day, 0)
        wanted = self._room(room)
        covered = [b.blocked(wanted.gap) for b in wanted.bookings]
        covered += [(block.start, block.end) for block in wanted.blocks]
        return [{"start": start, "end": end}
                for start, end in uncovered(*self._hours.on(day), covered)]

    def find(self, people, minutes, day):
        """The room and start of the earliest time that long on that day."""
        check_whole(people, 1)
        check_whole(minutes, 1)
        check_whole(day, 0)
        starts = [(self._first_start(entry["room"], day, minutes), entry["room"])
                  for entry in self.rooms() if entry["seats"] >= people]
        possible = [(start, room) for start, room in starts
                    if start is not None]
        if not possible:
            raise Refused("nothing_free")
        # Of equal starts `min` takes the first, so the order of rooms decides.
        start, room = min(possible, key=lambda pair: pair[0])
        return room, start

    def _first_start(self, room, day, minutes):
        """When the first free stretch that long begins, or None."""
        return next((stretch["start"] for stretch in self.free(room, day)
                     if stretch["end"] - stretch["start"] >= minutes), None)

    def _relocate(self, moves):
        """Gives bookings their new places: all of them, or none."""
        self._check_moves(moves)
        for move in moves:
            self._rooms[move.old_room].bookings.remove(move.old)
        for move in sorted(moves, key=lambda m: m.new.booking):
            self._rooms[move.new_room].bookings.append(move.new)
            self._messages.send("moved", move.new_room, move.new)

    def _check_moves(self, moves):
        """Checks every new place, given the other new ones.

        Of all that is refused, the error that takes precedence is raised.
        """
        leaving = [move.old for move in moves]
        refusals = []
        for move in moves:
            others = [m for m in moves if m is not move]
            room = self._rooms[move.new_room]
            arriving = [m.new for m in others if m.new_room == move.new_room]
            trial = replace(room, bookings=[*room.bookings, *arriving])
            try:
                self._check_placement(trial, move.new, moving=leaving,
                                      planned=[m.new for m in others])
            except Refused as refused:
                refusals.append(refused)
        if refusals:
            raise first_of(refusals)

    def _check_placement(self, room, wanted, moving=(), planned=()):
        """Every command that puts a booking to a time must pass this.

        The old bookings being moved are no obstacle and do not count towards
        the quota; `planned` bookings, not yet stored, do count.
        """
        if wanted.people > room.seats:
            raise Refused("too_small")
        if not self._hours.contain(wanted.start, wanted.end):
            raise Refused("outside_hours")
        if room.is_blocked(wanted.start, wanted.end):
            raise Refused("blocked")
        others = without([b for _, b in self._all()], moving)
        self._quotas.check(wanted, [*others, *planned])
        if any(other.is_closer_than(room.gap, wanted.start, wanted.end)
               for other in without(room.bookings, moving)):
            raise Refused("taken")

    def _fits(self, room, wanted):
        try:
            self._check_placement(room, wanted)
        except Refused:
            return False
        return True

    def _plan(self, room, first, step, times):
        """The bookings of a series, each checked given the ones before.

        They are tried on a copy of the room, so that the room stays as it is.
        """
        trial = replace(room, bookings=list(room.bookings))
        drafts = []
        for index in range(times):
            draft = replace(first, start=first.start + index * step,
                            end=first.end + index * step)
            self._check_placement(trial, draft, planned=drafts)
            trial.bookings.append(draft)
            drafts.append(draft)
        return drafts

    def _add(self, room, draft):
        """Numbers a checked booking, stores it and returns the number."""
        new = replace(draft, booking=next(self._numbers))
        self._rooms[room].bookings.append(new)
        self._messages.send("booked", room, new)
        return new.booking

    def _remove(self, room, booking):
        self._rooms[room].bookings.remove(booking)
        self._messages.send("cancelled", room, booking)

    def _remove_all(self, pairs):
        """Cancels the bookings of (room, booking) pairs, by booking number."""
        for room, booking in sorted(pairs, key=lambda pair: pair[1].booking):
            self._remove(room, booking)

    def _left_of(self, series):
        """The series' bookings and their rooms."""
        left = [(name, b) for name, b in self._all()
                if b.series is not None and b.series == series]
        if not left:
            raise Refused("unknown_series")
        return left

    def _all(self):
        """Every booking with the name of its room."""
        for name, room in self._rooms.items():
            for booking in room.bookings:
                yield name, booking

    def _room(self, room):
        if room not in self._rooms:
            raise Refused("unknown_room")
        return self._rooms[room]

    def _room_list(self, names):
        """The named rooms as every answer lists them: by seats, then name."""
        ordered = sorted(names, key=lambda n: (self._rooms[n].seats, n))
        return [{"room": n, "seats": self._rooms[n].seats} for n in ordered]

    def _find_block(self, number):
        """The block with this number, after the room it closes."""
        for room in self._rooms.values():
            for block in room.blocks:
                if block.block == number:
                    return room, block
        raise Refused("unknown_block")

    def _find(self, number):
        """The booking with this number and the name of its room."""
        for name, candidate in self._all():
            if candidate.booking == number:
                return name, candidate
        raise Refused("unknown_booking")
