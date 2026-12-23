"""The commands: each takes the store and the command object."""
from dataclasses import asdict
from operator import attrgetter

import values
from errors import Refused
from spans import repeated
from store import Hours


def now(store, command):
    time = values.whole_number(command["time"], at_least=store.now)
    store.advance_to(time)
    return {}


def add_room(store, command):
    name = values.new_room_name(command["room"])
    seats = values.whole_number(command["seats"], at_least=1)
    store.add_room(name, seats)
    return {}


def join(store, command):
    name = values.new_room_name(command["room"])
    parts = values.room_parts(command["parts"])
    store.join_rooms(name, parts)
    return {}


def remove_room(store, command):
    store.remove_room(command["room"])
    return {}


def rename_person(store, command):
    store.rename_person(command["person"], command["name"])
    return {}


def book(store, command):
    start, end = values.time_span(command["start"], command["end"])
    people = people_of(command)
    wanted = (command["room"], start, end, command["person"], people)
    try:
        booking = store.book(*wanted)
    except Refused as refusal:
        if not may_wait(command, refusal):
            raise
        return {"waiting": store.waitlist.add(*wanted)}
    return {"booking": booking.number, **minutes_of_persons(store, [booking])}


def may_wait(command, refusal):
    """Whether the refused booking becomes a waiting request instead."""
    return command.get("wait") is True and str(refusal) == "taken"


def people_of(command):
    """The `people` of a command; without the field, one."""
    return values.whole_number(command.get("people", 1), at_least=1)


def book_series(store, command):
    span = values.time_span(command["start"], command["end"])
    people = people_of(command)
    days = values.whole_number(command["every"], at_least=1)
    times = values.whole_number(command["times"], at_least=1)
    spans = repeated(span, days * values.MINUTES_PER_DAY, times)
    series, made = store.book_series(
        command["room"], spans, command["person"], people)
    return {
        "series": series,
        "bookings": [booking.number for booking in made],
        **minutes_of_persons(store, made),
    }


def move(store, command):
    start, end = values.time_span(command["start"], command["end"])
    booking = store.move(command["booking"], command["room"], start, end)
    return minutes_of_persons(store, [booking])


def swap(store, command):
    first, second = command["first"], command["second"]
    values.require(first != second)
    return minutes_of_persons(store, store.swap(first, second))


def minutes_of_persons(store, placed):
    """The `minutes` field for the bookings just given a place and time."""
    persons = {booking.person for booking in placed}
    return {"minutes": store.minutes_booked_by(persons)}


def cancel(store, command):
    store.cancel(command["booking"])
    return {}


def confirm(store, command):
    store.confirm(command["booking"])
    return {}


def cancel_series(store, command):
    return {"cancelled": store.cancel_series(command["series"])}


def cancel_waiting(store, command):
    store.waitlist.end(command["waiting"])
    return {}


def block(store, command):
    start, end = values.time_span(command["start"], command["end"])
    return {"block": store.block(command["room"], start, end)}


def unblock(store, command):
    store.blocklist.end(command["block"])
    return {}


def set_hours(store, command):
    opening, closing = values.opening_hours(command["open"], command["close"])
    return asdict(store.set_hours(Hours(opening, closing)))


def set_gap(store, command):
    minutes = values.whole_number(command["minutes"], at_least=0)
    return store.set_gap(command["room"], minutes)


def set_quota(store, command):
    minutes = values.whole_number_or_none(command["minutes"], at_least=0)
    return store.set_quota(command["person"], minutes)


def set_confirm(store, command):
    minutes = values.whole_number_or_none(command["minutes"], at_least=1)
    return store.set_confirm(minutes)


def find(store, command):
    people = values.whole_number(command["people"], at_least=1)
    minutes = values.whole_number(command["minutes"], at_least=1)
    day = values.day_of(command, store.now)
    room, start = store.earliest_free(people, minutes, day)
    return {"room": room, "start": start}


def bookings(store, command):
    found = store.bookings_in(command["room"])
    return [booking_entry(b) for b in sorted(found, key=attrgetter("start"))]


def booking_entry(booking):
    return {"booking": booking.number, **time_and_persons(booking)}


def plan(store, command):
    day = values.day_of(command, store.now)
    in_room_order = [
        booking
        for room in store.rooms()
        for booking in store.bookings_in(room.name)
        if values.day_number(booking.start) == day
    ]
    # The sort is stable: equal starts stay in the order of the rooms.
    by_start = sorted(in_room_order, key=attrgetter("start"))
    return [plan_entry(b) for b in by_start]


def plan_entry(booking):
    return {
        "booking": booking.number,
        "room": booking.room,
        **time_and_persons(booking),
        "confirmed": booking.confirmed,
    }


def waiting(store, command):
    found = store.waiting_for(command["room"])
    return [waiting_entry(r) for r in highest_first(found)]


def highest_first(numbered):
    return sorted(numbered, key=attrgetter("number"), reverse=True)


def waiting_entry(request):
    return {"waiting": request.number, **time_and_persons(request)}


def blocks(store, command):
    found = store.blocks_in(command["room"])
    return [block_entry(b) for b in highest_first(found)]


def block_entry(closure):
    return {"block": closure.number, "start": closure.start, "end": closure.end}


def time_and_persons(claim):
    """The fields that lists of bookings and of waiting requests share."""
    return {
        "start": claim.start,
        "end": claim.end,
        "person": claim.person,
        "people": claim.people,
    }


def rooms(store, command):
    return [room_entry(r) for r in store.rooms()]


def room_entry(room):
    return {"room": room.name, "seats": room.seats}


def usage(store, command):
    week = values.week_of(command, store.now)
    return [
        {"room": room, "minutes": minutes}
        for room, minutes in store.usage(week)
    ]


def free(store, command):
    day = values.day_of(command, store.now)
    spans = store.free_spans(command["room"], day)
    return [{"start": start, "end": end} for start, end in spans]


def messages(store, command):
    sent = store.mailbox.sent_to(command["person"])
    return [message_entry(m) for m in sent]


def message_entry(message):
    booking = message.booking
    return {
        "kind": message.kind,
        "booking": booking.number,
        "room": booking.room,
        "start": booking.start,
        "end": booking.end,
    }


# Commands that change something: they return the fields of the answer.
CHANGES = {
    "now": now,
    "add_room": add_room,
    "join": join,
    "remove_room": remove_room,
    "rename_person": rename_person,
    "book": book,
    "move": move,
    "swap": swap,
    "cancel": cancel,
    "confirm": confirm,
    "book_series": book_series,
    "cancel_series": cancel_series,
    "cancel_waiting": cancel_waiting,
    "block": block,
    "unblock": unblock,
}

# Commands named set_...: they return the value that was valid until then,
# which is answered as `before`.
SETTINGS = {
    "set_hours": set_hours,
    "set_gap": set_gap,
    "set_quota": set_quota,
    "set_confirm": set_confirm,
}

# Commands that only read and answer with other than a list: they return the
# fields of the answer.
LOOKUPS = {
    "find": find,
}

# Commands that only read and answer with a list: the name of the list field
# and the function returning the whole list. All of them can carry `first`.
LISTINGS = {
    "bookings": ("bookings", bookings),
    "plan": ("bookings", plan),
    "rooms": ("rooms", rooms),
    "usage": ("rooms", usage),
    "free": ("free", free),
    "messages": ("messages", messages),
    "waiting": ("waiting", waiting),
    "blocks": ("blocks", blocks),
}


def answer(store, command):
    """The answer to one command."""
    try:
        fields = run(store, command)
    except Refused as refusal:
        return {"ok": False, "error": str(refusal)}
    # After every accepted command, its answer already being complete.
    store.book_waiting()
    store.mailbox.send()
    return {"ok": True, **fields}


def run(store, command):
    name = command["do"]
    # `do` may be any JSON value, also one that cannot be a dict key.
    if not isinstance(name, str):
        raise Refused("unknown_command")
    if name in CHANGES:
        return CHANGES[name](store, command)
    if name in SETTINGS:
        return {"before": SETTINGS[name](store, command)}
    if name in LOOKUPS:
        return LOOKUPS[name](store, command)
    if name in LISTINGS:
        field, listing = LISTINGS[name]
        return {field: first_entries(store, command, listing)}
    raise Refused("unknown_command")


def first_entries(store, command, listing):
    """The list, cut to `first` entries if the command carries it."""
    limit = None
    # Checked before the listing runs: bad_value precedes its lookups.
    if "first" in command:
        limit = values.whole_number(command["first"], at_least=1)
    return listing(store, command)[:limit]
