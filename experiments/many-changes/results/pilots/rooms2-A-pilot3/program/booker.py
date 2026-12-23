"""The room booking commands, kept in memory.

Rules that also hold for commands added later:
- Errors take precedence in this order: unknown_command, bad_value,
  unknown_room, unknown_booking, unknown_series, unknown_waiting,
  unknown_block, exists, past, too_small, outside_hours, blocked, over_quota,
  taken, nothing_free. So a handler checks in that order.
- A command that gives bookings a place and time, be they new or changed, checks
  room, present time, people, hours, blocks and quota with
  `Booker.require_place` and answers with `minutes` from
  `Booker.booked_minutes`, in addition to its other fields. Bookings that
  already exist stay when the hours change. A command that places several
  bookings at once uses `Booker.require_places`, so that the order of the errors
  holds over all of them.
- A refused command changes nothing at all. So a handler makes all its checks
  before its first change.
- A command whose name begins with `set_` answers with `before`, the value that
  was valid until then.
- A `day` or `week` that a command takes is a whole number of at least 0,
  otherwise bad_value. It can be left out: then it is the day, or week, of the
  present time, `Booker.now`.
- Nothing gets a time that starts before now, and a booking that has started
  (`Booker.has_started`) is not changed. A command that names bookings to end
  or change checks them with `Booker.require_changeable`; one that finds them
  itself leaves out the started ones. What gets a time without
  `Booker.require_place` is checked with `Booker.require_ahead`. Only the end
  of a room ends started bookings, without a message.
- A command that makes a room takes its name from `new_room_name`.
- What is kept for a room, `Booker.end_room` ends.
- What is kept for a person, `Booker.rename_person` hands to the new name.
- What is booked or blocked in a room also counts for every room that is in its
  way (`Booker.in_way`). Only the lists of what was booked for a room, and the
  end of a room, look at that room alone. `usage` counts a booking for its room
  and the parts of that room (`Booker.counts_for`), not for all in its way.
- A command that only reads goes into `Booker.readers`, which gives its lists
  the `first` field.
- A list of numbered things begins with the highest number, unless its
  requirement names another order.
- A list of rooms is made by `Booker.room_list`, which sorts it by seats, the
  most first, then by name.
- A rule about when a booking is possible, other than one about people, belongs
  in `Booker.open_time` or `Booker.blocked_times`, so that booking and `free`
  both follow it.
- A booking is made, moved and ended only by `Booker.add_booking`,
  `Booker.move_booking` and `Booker.end_booking`, which see to the message to
  its person. A command calls at most one of them for each booking.
  `Booker.move_booking` also takes back the confirmation of a booking that gets
  a new place or time.
- After every accepted command `Booker.run` tries the waiting requests, so a
  command does not do that itself.
"""


MINUTES_PER_DAY = 24 * 60
MINUTES_PER_WEEK = 7 * MINUTES_PER_DAY


class Refused(Exception):
    """A command that is answered with an error code."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def require(condition, code):
    if not condition:
        raise Refused(code)


def is_whole(value):
    # JSON true and false arrive as bool, which Python counts as int.
    return isinstance(value, int) and not isinstance(value, bool)


def require_number(number, numbered, code):
    """Refuses what is not the number of one of the `numbered` things."""
    require(is_whole(number) and number in numbered, code)


def require_count(value):
    require(is_whole(value) and value >= 1, "bad_value")
    return value


def require_from_zero(value):
    """For minutes and days: a whole number of at least 0."""
    require(is_whole(value) and value >= 0, "bad_value")
    return value


def requested_minutes(command, require_valid):
    """The minutes of a setting that null turns off, then None."""
    # Checked first: minutes left out is not the same as null.
    require("minutes" in command, "bad_value")
    minutes = command["minutes"]
    return None if minutes is None else require_valid(minutes)


def requested_place(command):
    room, start, end = command["room"], command["start"], command["end"]
    require(is_whole(start) and is_whole(end), "bad_value")
    require(0 <= start < end, "bad_value")
    return room, start, end


def requested_booking(command):
    room, start, end = requested_place(command)
    people = require_count(command.get("people", 1))
    return {"room": room, "start": start, "end": end,
            "person": command["person"], "people": people}


def place_of(booking):
    """Where and when the booking is."""
    return {field: booking[field] for field in ("room", "start", "end")}


def days_later(booking, days):
    shift = days * MINUTES_PER_DAY
    start, end = booking["start"] + shift, booking["end"] + shift
    return {**booking, "start": start, "end": end}


def week_of(booking):
    # A booking lies within one day, so its start tells its week.
    return booking["start"] // MINUTES_PER_WEEK


def numbered_entry(kind, number, booking):
    """A booking, or a request for one, as it stands in a list."""
    return {
        kind: number,
        "start": booking["start"],
        "end": booking["end"],
        "person": booking["person"],
        "people": booking["people"],
    }


def total_minutes(bookings):
    return sum(booking["end"] - booking["start"] for booking in bookings)


def new_room_name(raw):
    name = raw.strip()
    require(0 < len(name) <= 12, "bad_value")
    return name


def requested_parts(raw):
    """The different names among the parts of a joined room, at least two."""
    require(isinstance(raw, list), "bad_value")
    require(all(isinstance(name, str) for name in raw), "bad_value")
    parts = tuple(dict.fromkeys(raw))
    require(len(parts) >= 2, "bad_value")
    return parts


def new_hours(opening, closing):
    require(is_whole(opening) and is_whole(closing), "bad_value")
    require(0 <= opening < closing <= MINUTES_PER_DAY, "bad_value")
    return {"open": opening, "close": closing}


def overlaps(start, end, stretch):
    stretch_start, stretch_end = stretch
    return start < stretch_end and stretch_start < end


def overlaps_any(start, end, stretches):
    return any(overlaps(start, end, stretch) for stretch in stretches)


def unblocked(window, blocked):
    """The longest stretches of the window that overlap no blocked one."""
    start, closing = window
    stretches = []
    # The end of the window closes the last stretch like a blocked time.
    for blocked_start, blocked_end in [*sorted(blocked), (closing, closing)]:
        end = min(blocked_start, closing)
        if start < end:
            stretches.append({"start": start, "end": end})
        start = max(start, blocked_end)
    return stretches


def not_in_room(numbered, room):
    """The `numbered` bookings, requests or blocks of all other rooms."""
    return {n: item for n, item in numbered.items() if item["room"] != room}


def shorten_lists(answer, count):
    return {
        field: value[:count] if isinstance(value, list) else value
        for field, value in answer.items()
    }


class Booker:
    def __init__(self):
        self.rooms = {}  # name -> seats
        self.gaps = {}  # name -> minutes, for the rooms where a gap was set
        self.parts = {}  # name -> names of its parts, for the joined rooms
        self.bookings = {}  # number -> booking, cancelled ones removed
        self.last_number = 0
        self.last_series = 0
        self.waiting = {}  # number -> booking not made yet, oldest first
        self.last_waiting = 0
        self.blocks = {}  # number -> room and time, ended ones removed
        self.last_block = 0
        self.now = 0  # the present time, never goes back
        self.messages = []  # (person, message), oldest first
        self.unsent = []  # like messages, those of the running command
        # (person, minutes per week) for the persons with a limit. A list,
        # not a dict: a person may be any JSON value.
        self.quotas = []
        # How long before its start a booking must be confirmed, or None.
        self.confirm_minutes = None
        # Minutes from the beginning of the day, the same for every day.
        self.hours = {"open": 0, "close": MINUTES_PER_DAY}
        self.writers = {
            "now": self.set_now,
            "add_room": self.add_room,
            "join": self.join,
            "remove_room": self.remove_room,
            "book": self.book,
            "move": self.move,
            "swap": self.swap,
            "cancel": self.cancel,
            "confirm": self.confirm,
            "book_series": self.book_series,
            "cancel_series": self.cancel_series,
            "set_hours": self.set_hours,
            "set_gap": self.set_gap,
            "set_quota": self.set_quota,
            "set_confirm": self.set_confirm,
            "cancel_waiting": self.cancel_waiting,
            "block": self.block,
            "unblock": self.unblock,
            "rename_person": self.rename_person,
        }
        self.readers = {
            "bookings": self.list_bookings,
            "rooms": self.list_rooms,
            "free": self.list_free,
            "find": self.find_time,
            "messages": self.list_messages,
            "waiting": self.list_waiting,
            "blocks": self.list_blocks,
            "usage": self.list_usage,
            "plan": self.list_plan,
        }

    def answer(self, command):
        try:
            return {"ok": True, **self.run(command)}
        except Refused as refusal:
            return {"ok": False, "error": refusal.code}

    def run(self, command):
        answer = self.dispatch(command)
        # Reached only by accepted commands: a refusal raises before this.
        self.book_waiting()
        self.send_messages()
        return answer

    def dispatch(self, command):
        name = command.get("do")
        require(isinstance(name, str), "unknown_command")
        if name in self.readers:
            return self.read(self.readers[name], command)
        require(name in self.writers, "unknown_command")
        return self.writers[name](command)

    def read(self, handler, command):
        if "first" not in command:
            return handler(command)
        count = require_count(command["first"])
        return shorten_lists(handler(command), count)

    def add_booking(self, booking):
        self.last_number += 1
        self.bookings[self.last_number] = booking
        self.note_message("booked", self.last_number)
        return self.last_number

    def move_booking(self, number, room, start, end):
        booking = self.bookings[number]
        place = {"room": room, "start": start, "end": end}
        if place != place_of(booking):
            booking.pop("confirmed", None)
        booking.update(place)
        self.note_message("moved", number)

    def end_booking(self, number):
        if not self.has_started(self.bookings[number]):
            self.note_message("cancelled", number)
        del self.bookings[number]

    def note_message(self, kind, number):
        """Notes a message about the booking as it is now."""
        booking = self.bookings[number]
        message = {
            "kind": kind,
            "booking": number,
            "room": booking["room"],
            "start": booking["start"],
            "end": booking["end"],
        }
        self.unsent.append((booking["person"], message))

    def send_messages(self):
        """Sends the noted messages in the order of the booking numbers."""
        self.messages += sorted(self.unsent, key=lambda m: m[1]["booking"])
        self.unsent = []

    def add_waiting(self, booking):
        self.last_waiting += 1
        self.waiting[self.last_waiting] = booking
        return self.last_waiting

    def book_waiting(self):
        """Tries each waiting request once, in the order of their numbers."""
        for number, booking in list(self.waiting.items()):
            if self.is_bookable(booking):
                del self.waiting[number]
                self.add_booking(booking)

    def is_bookable(self, booking):
        try:
            self.require_room(booking["room"])
            self.require_place(booking)
        except Refused:
            return False
        return True

    def require_room(self, room):
        require(room in self.rooms, "unknown_room")

    def bookings_in(self, room):
        return [(n, b) for n, b in self.bookings.items() if b["room"] == room]

    def require_booking(self, number):
        require_number(number, self.bookings, "unknown_booking")

    def has_started(self, booking):
        """Also for a request or block: whether it starts before now."""
        return booking["start"] < self.now

    def require_ahead(self, booking):
        require(not self.has_started(booking), "past")

    def require_changeable(self, *numbers):
        """Refuses numbers that are not all of bookings yet to start."""
        for number in numbers:
            self.require_booking(number)
        for number in numbers:
            self.require_ahead(self.bookings[number])

    def series_bookings(self, series):
        """The numbers of the series' bookings yet to start, at least one."""
        # Checked first: bookings outside a series would match None.
        require(is_whole(series), "unknown_series")
        numbers = [
            number
            for number, booking in self.bookings.items()
            if booking.get("series") == series
            and not self.has_started(booking)
        ]
        require(numbers, "unknown_series")
        return numbers

    def require_place(self, booking, moving=(), planned=()):
        """Refuses what a booking in this known room may not be.

        The bookings with the numbers `moving` are being replaced, so they
        are no obstacle and do not count for the quota. The `planned`
        bookings, not made yet, are obstacles and count like made ones.
        """
        self.require_places([(booking, planned)], moving)

    def require_places(self, places, moving):
        """Like `require_place` for several pairs of booking and `planned`.

        Each rule is checked for all of them before the next rule.
        """
        rules = (
            self.require_not_past,
            self.require_seats,
            self.require_within_hours,
            self.require_not_blocked,
            self.require_within_quota,
            self.require_not_taken,
        )
        for rule in rules:
            for booking, planned in places:
                rule(booking, moving, planned)

    def require_not_past(self, booking, moving, planned):
        self.require_ahead(booking)

    def require_seats(self, booking, moving, planned):
        require(booking["people"] <= self.rooms[booking["room"]], "too_small")

    def require_within_hours(self, booking, moving, planned):
        # Hours never pass midnight, so this also keeps a booking in one day.
        start, end = booking["start"], booking["end"]
        opening, closing = self.open_time(start // MINUTES_PER_DAY)
        require(opening <= start and end <= closing, "outside_hours")

    def require_not_blocked(self, booking, moving, planned):
        closed = self.block_times(booking["room"])
        start, end = booking["start"], booking["end"]
        require(not overlaps_any(start, end, closed), "blocked")

    def require_within_quota(self, booking, moving, planned):
        person = booking["person"]
        quota = self.quota_of(person)
        if quota is None:
            return
        others = [b for n, b in self.bookings.items() if n not in moving]
        same_week = [
            other
            for other in [*others, *planned]
            if other["person"] == person
            and week_of(other) == week_of(booking)
        ]
        require(total_minutes([*same_week, booking]) <= quota, "over_quota")

    def require_not_taken(self, booking, moving, planned):
        taken = self.blocked_times(booking["room"], moving, planned)
        start, end = booking["start"], booking["end"]
        require(not overlaps_any(start, end, taken), "taken")

    def quota_of(self, person):
        return next((m for p, m in self.quotas if p == person), None)

    def blocked_times(self, room, moving=(), planned=()):
        """The stretches of time that no booking of the room may overlap.

        Each booking and each block of a room in its way takes its own time
        and a gap before and after.
        """
        in_way = self.in_way_of(self.bookings, room)
        made = [b for n, b in in_way if n not in moving]
        coming = [b for b in planned if self.in_way(room, b["room"])]
        booked = [self.kept_clear(room, b) for b in [*made, *coming]]
        return [*booked, *self.block_times(room)]

    def kept_clear(self, room, item):
        """The time of a booking or block with the gap a booking of the room
        must keep from it.
        """
        gap = max(self.gap_of(room), self.gap_of(item["room"]))
        return item["start"] - gap, item["end"] + gap

    def parts_of(self, room):
        """The rooms that are used by whoever uses the room."""
        return self.parts.get(room, (room,))

    def in_way(self, room, other):
        return not set(self.parts_of(room)).isdisjoint(self.parts_of(other))

    def in_way_of(self, numbered, room):
        """The `numbered` bookings or blocks of the rooms in the room's way."""
        return [
            (number, item)
            for number, item in numbered.items()
            if self.in_way(room, item["room"])
        ]

    def blocks_in(self, room):
        return [(n, b) for n, b in self.blocks.items() if b["room"] == room]

    def block_times(self, room):
        blocks = self.in_way_of(self.blocks, room)
        return [self.kept_clear(room, block) for _, block in blocks]

    def gap_of(self, room):
        return self.gaps.get(room, 0)

    def booked_minutes(self, numbers):
        """All minutes booked by the persons of the bookings `numbers`."""
        # A list, not a set: a person may be any JSON value.
        persons = [self.bookings[number]["person"] for number in numbers]
        return total_minutes(
            booking
            for booking in self.bookings.values()
            if booking["person"] in persons
        )

    def open_time(self, day):
        """From when until when the day can still be booked, by the hours.

        The beginning is not before the end for a day that is over.
        """
        day_start = day * MINUTES_PER_DAY
        opening = max(day_start + self.hours["open"], self.now)
        return opening, day_start + self.hours["close"]

    def room_list(self, names):
        ordered = sorted(names, key=lambda name: (-self.rooms[name], name))
        return [{"room": name, "seats": self.rooms[name]} for name in ordered]

    def add_room(self, command):
        room = new_room_name(command["room"])
        seats = require_count(command.get("seats"))
        require(room not in self.rooms, "exists")
        self.rooms[room] = seats
        return {}

    def join(self, command):
        room = new_room_name(command["room"])
        parts = requested_parts(command.get("parts"))
        require(not any(part in self.parts for part in parts), "bad_value")
        for part in parts:
            self.require_room(part)
        require(room not in self.rooms, "exists")
        self.rooms[room] = sum(self.rooms[part] for part in parts)
        self.parts[room] = parts
        return {}

    def remove_room(self, command):
        room = command["room"]
        self.require_room(room)
        joined = [name for name, parts in self.parts.items() if room in parts]
        for name in (room, *joined):
            self.end_room(name)
        return {}

    def end_room(self, room):
        for number, _ in self.bookings_in(room):
            self.end_booking(number)
        # Nothing of the room may stay for a new one of the same name.
        self.waiting = not_in_room(self.waiting, room)
        self.blocks = not_in_room(self.blocks, room)
        self.gaps.pop(room, None)
        self.parts.pop(room, None)
        del self.rooms[room]

    def book(self, command):
        booking = requested_booking(command)
        self.require_room(booking["room"])
        try:
            self.require_place(booking)
        except Refused as refusal:
            if refusal.code != "taken" or command.get("wait") is not True:
                raise
            return {"waiting": self.add_waiting(booking)}
        number = self.add_booking(booking)
        return {"booking": number, "minutes": self.booked_minutes([number])}

    def book_series(self, command):
        first = requested_booking(command)
        every = require_count(command.get("every"))
        times = require_count(command.get("times"))
        self.require_room(first["room"])
        planned = self.plan_series(first, every, times)
        self.last_series += 1
        numbers = [
            self.add_booking({**booking, "series": self.last_series})
            for booking in planned
        ]
        return {
            "series": self.last_series,
            "bookings": numbers,
            "minutes": self.booked_minutes(numbers),
        }

    def plan_series(self, first, every, times):
        """The bookings of a series, each allowed after those before it."""
        planned = []
        for index in range(times):
            booking = days_later(first, index * every)
            self.require_place(booking, planned=planned)
            planned.append(booking)
        return planned

    def move(self, command):
        room, start, end = requested_place(command)
        self.require_room(room)
        number = command["booking"]
        self.require_changeable(number)
        booking = self.bookings[number]
        moved = {**booking, "room": room, "start": start, "end": end}
        self.require_place(moved, moving=[number])
        self.move_booking(number, room, start, end)
        return {"minutes": self.booked_minutes([number])}

    def swap(self, command):
        numbers = command["first"], command["second"]
        # Whole numbers only: Python counts 1, 1.0 and true as equal.
        twice = all(map(is_whole, numbers)) and numbers[0] == numbers[1]
        require(not twice, "bad_value")
        self.require_changeable(*numbers)
        one, other = (self.bookings[number] for number in numbers)
        new_one = {**one, **place_of(other)}
        new_other = {**other, **place_of(one)}
        self.require_places(
            [(new_one, [new_other]), (new_other, [new_one])], moving=numbers)
        for number, booking in zip(numbers, (new_one, new_other)):
            self.move_booking(number, **place_of(booking))
        return {"minutes": self.booked_minutes(numbers)}

    def cancel(self, command):
        number = command["booking"]
        self.require_changeable(number)
        self.end_booking(number)
        return {}

    def confirm(self, command):
        number = command["booking"]
        self.require_changeable(number)
        self.bookings[number]["confirmed"] = True
        return {}

    def cancel_series(self, command):
        numbers = self.series_bookings(command["series"])
        for number in numbers:
            self.end_booking(number)
        return {"cancelled": len(numbers)}

    def cancel_waiting(self, command):
        number = command["waiting"]
        require_number(number, self.waiting, "unknown_waiting")
        del self.waiting[number]
        return {}

    def block(self, command):
        room, start, end = requested_place(command)
        self.require_room(room)
        block = {"room": room, "start": start, "end": end}
        self.require_ahead(block)
        self.last_block += 1
        self.blocks[self.last_block] = block
        self.end_bookings_during(room, start, end)
        return {"block": self.last_block}

    def end_bookings_during(self, room, start, end):
        for number, booking in self.in_way_of(self.bookings, room):
            if self.has_started(booking):
                continue
            if overlaps(start, end, (booking["start"], booking["end"])):
                self.end_booking(number)

    def unblock(self, command):
        number = command["block"]
        require_number(number, self.blocks, "unknown_block")
        del self.blocks[number]
        return {}

    def set_now(self, command):
        time = command.get("time")
        require(is_whole(time) and time >= self.now, "bad_value")
        self.now = time
        self.waiting = {
            number: booking
            for number, booking in self.waiting.items()
            if not self.has_started(booking)
        }
        self.cancel_unconfirmed()
        return {}

    def cancel_unconfirmed(self):
        """Cancels the bookings that were not confirmed in time."""
        if self.confirm_minutes is None:
            return
        for number, booking in list(self.bookings.items()):
            if self.is_overdue(booking):
                self.end_booking(number)

    def is_overdue(self, booking):
        """Whether it is too late to confirm the booking, yet to start."""
        if booking.get("confirmed") or self.has_started(booking):
            return False
        return booking["start"] < self.now + self.confirm_minutes

    def set_hours(self, command):
        before = self.hours
        self.hours = new_hours(command.get("open"), command.get("close"))
        return {"before": before}

    def set_gap(self, command):
        room = command["room"]
        minutes = require_from_zero(command.get("minutes"))
        self.require_room(room)
        before = self.gap_of(room)
        self.gaps[room] = minutes
        return {"before": before}

    def set_quota(self, command):
        person = command["person"]
        minutes = requested_minutes(command, require_from_zero)
        before = self.quota_of(person)
        self.replace_quotas([person], person, minutes)
        return {"before": before}

    def replace_quotas(self, persons, person, minutes):
        """Drops the quotas of the `persons` and gives `person` this one."""
        others = [(p, m) for p, m in self.quotas if p not in persons]
        self.quotas = [*others, (person, minutes)]

    def rename_person(self, command):
        person, name = command["person"], command["name"]
        self.rename_in_bookings(person, name)
        self.rename_in_messages(person, name)
        self.rename_in_quotas(person, name)
        return {}

    def rename_in_bookings(self, person, name):
        """In the bookings made and in the waiting requests."""
        for booking in [*self.bookings.values(), *self.waiting.values()]:
            if booking["person"] == person:
                booking["person"] = name

    def rename_in_messages(self, person, name):
        # Renaming in place keeps the order in which they were sent.
        self.messages = [
            (name if to == person else to, message)
            for to, message in self.messages
        ]

    def rename_in_quotas(self, person, name):
        minutes = self.quota_of(name)
        if minutes is None:
            minutes = self.quota_of(person)
        self.replace_quotas([person, name], name, minutes)

    def set_confirm(self, command):
        minutes = requested_minutes(command, require_count)
        before = self.confirm_minutes
        self.confirm_minutes = minutes
        return {"before": before}

    def list_bookings(self, command):
        room = command["room"]
        self.require_room(room)
        entries = [
            numbered_entry("booking", number, booking)
            for number, booking in self.bookings_in(room)
        ]
        return {"bookings": sorted(entries, key=lambda e: e["start"])}

    def list_plan(self, command):
        day = self.requested_day(command)
        entries = [
            self.plan_entry(number, booking)
            for room in self.room_list(self.rooms)
            for number, booking in self.bookings_in(room["room"])
            if booking["start"] // MINUTES_PER_DAY == day
        ]
        # The sort is stable: equal starts stay in the order of the rooms.
        return {"bookings": sorted(entries, key=lambda e: e["start"])}

    def plan_entry(self, number, booking):
        return {
            **numbered_entry("booking", number, booking),
            "room": booking["room"],
            "confirmed": booking.get("confirmed", False),
        }

    def list_waiting(self, command):
        room = command["room"]
        self.require_room(room)
        entries = [
            numbered_entry("waiting", number, booking)
            for number, booking in reversed(self.waiting.items())
            if booking["room"] == room
        ]
        return {"waiting": entries}

    def list_blocks(self, command):
        room = command["room"]
        self.require_room(room)
        entries = [
            {"block": number, "start": block["start"], "end": block["end"]}
            for number, block in reversed(self.blocks_in(room))
        ]
        return {"blocks": entries}

    def list_rooms(self, command):
        return {"rooms": self.room_list(self.rooms)}

    def requested_day(self, command):
        today = self.now // MINUTES_PER_DAY
        return require_from_zero(command.get("day", today))

    def requested_week(self, command):
        this_week = self.now // MINUTES_PER_WEEK
        return require_from_zero(command.get("week", this_week))

    def list_usage(self, command):
        week = self.requested_week(command)
        of_week = [b for b in self.bookings.values() if week_of(b) == week]
        entries = [
            self.usage_entry(entry["room"], of_week)
            for entry in self.room_list(self.rooms)
        ]
        return {"rooms": entries}

    def usage_entry(self, room, bookings):
        counted = [b for b in bookings if self.counts_for(b, room)]
        return {"room": room, "minutes": total_minutes(counted)}

    def counts_for(self, booking, room):
        """Whether the booking is one of the room or of a room it is part of."""
        booked = booking["room"]
        return room == booked or room in self.parts_of(booked)

    def list_free(self, command):
        room = command["room"]
        day = self.requested_day(command)
        self.require_room(room)
        return {"free": self.free_stretches(room, day)}

    def free_stretches(self, room, day):
        return unblocked(self.open_time(day), self.blocked_times(room))

    def find_time(self, command):
        people = require_count(command.get("people"))
        minutes = require_count(command.get("minutes"))
        day = self.requested_day(command)
        seating = [name for name, seats in self.rooms.items() if seats >= people]
        found = [
            {"room": entry["room"], "start": start}
            for entry in self.room_list(seating)
            for start in self.possible_starts(entry["room"], day, minutes)
        ]
        require(found, "nothing_free")
        # Of equally early ones min takes the first, so the list order decides.
        return min(found, key=lambda place: place["start"])

    def possible_starts(self, room, day, minutes):
        """The beginnings of the free stretches that are long enough."""
        return [
            stretch["start"]
            for stretch in self.free_stretches(room, day)
            if stretch["end"] - stretch["start"] >= minutes
        ]

    def list_messages(self, command):
        person = command["person"]
        sent = [message for to, message in self.messages if to == person]
        return {"messages": sent}
