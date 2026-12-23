"""What each command does, and how its answer is put together."""

from dataclasses import asdict
from typing import Callable, NamedTuple, Optional

from errors import Refused
from store import MINUTES_PER_DAY, Hours
from values import (
    new_room_name, require_different, room_parts, true_or_false, whole_number,
)


def add_room(store, command):
    name = new_room_name(command["room"])
    seats = whole_number(command.get("seats"), least=1)
    store.add_room(name, seats)
    return {}


def join(store, command):
    name = new_room_name(command["room"])
    store.join_rooms(name, room_parts(command.get("parts")))
    return {}


def remove_room(store, command):
    store.remove_room(command["room"])
    return {}


def new_time(command):
    """Return the start and end that a command gives to a booking or block."""
    start = whole_number(command["start"], least=0)
    end = whole_number(command["end"], least=start + 1)
    return start, end


def placed_fields(store, placed):
    """Return what every command that places bookings has to answer.

    `placed` holds all bookings that the command gave a place and time.
    """
    return {"minutes": store.minutes_of_persons(placed)}


def party_size(command):
    """Return for how many people a command books."""
    return whole_number(command.get("people", 1), least=1)


def book(store, command):
    start, end = new_time(command)
    people = party_size(command)
    wait = true_or_false(command.get("wait", False))
    wanted = (command["room"], start, end, command["person"], people)
    try:
        booking = store.book(*wanted)
    except Refused as refusal:
        if not wait or refusal.code != "taken":
            raise
        return {"waiting": store.add_waiting(*wanted)}
    return {"booking": booking.number, **placed_fields(store, [booking])}


def book_series(store, command):
    start, end = new_time(command)
    people = party_size(command)
    every = whole_number(command["every"], least=1)
    times = whole_number(command["times"], least=1)
    step = every * MINUTES_PER_DAY
    # Made one at a time: a refusal ends even a series of very many times.
    stretches = (
        (start + i * step, end + i * step) for i in range(times)
    )
    series, booked = store.book_series(
        command["room"], stretches, command["person"], people
    )
    return {
        "series": series,
        "bookings": [b.number for b in booked],
        **placed_fields(store, booked),
    }


def move(store, command):
    start, end = new_time(command)
    booking = store.move(command["booking"], command["room"], start, end)
    return placed_fields(store, [booking])


def swap(store, command):
    first, second = command["first"], command["second"]
    require_different(first, second)
    return placed_fields(store, store.swap(first, second))


def cancel(store, command):
    store.cancel(command["booking"])
    return {}


def cancel_series(store, command):
    return {"cancelled": store.cancel_series(command["series"])}


def cancel_waiting(store, command):
    store.cancel_waiting(command["waiting"])
    return {}


def block(store, command):
    start, end = new_time(command)
    return {"block": store.block(command["room"], start, end)}


def unblock(store, command):
    store.unblock(command["block"])
    return {}


def blocks(store, command):
    found = store.blocks_in(command["room"])
    return {"blocks": [
        {"block": b.number, "start": b.start, "end": b.end} for b in found
    ]}


def entry(kind, booking):
    """Return how a list shows a booking or a waiting request, as `kind`."""
    return {
        kind: booking.number,
        "start": booking.start,
        "end": booking.end,
        "person": booking.person,
        "people": booking.people,
    }


def bookings(store, command):
    found = store.bookings_in(command["room"])
    return {"bookings": [entry("booking", b) for b in found]}


def plan_entry(store, booking):
    """Return how the plan of a day shows a booking."""
    return {
        **entry("booking", booking),
        "room": booking.room,
        "confirmed": store.is_confirmed(booking),
    }


def plan(store, command):
    found = store.bookings_on(day_of(store, command))
    return {"bookings": [plan_entry(store, b) for b in found]}


def waiting(store, command):
    found = store.waiting_in(command["room"])
    return {"waiting": [entry("waiting", w) for w in found]}


def messages(store, command):
    return {"messages": store.messages_to(command["person"])}


def day_of(store, command):
    """Return the day that a command asks about, today if it names none."""
    return whole_number(command.get("day", store.today), least=0)


def free(store, command):
    day = day_of(store, command)
    found = store.free_stretches(command["room"], day)
    return {"free": [stretch._asdict() for stretch in found]}


def find(store, command):
    people = whole_number(command.get("people"), least=1)
    minutes = whole_number(command.get("minutes"), least=1)
    room, start = store.earliest_free(people, minutes, day_of(store, command))
    return {"room": room, "start": start}


def room_entry(room):
    return {"room": room.name, "seats": room.seats}


def rooms(store, command):
    return {"rooms": [room_entry(r) for r in store.rooms()]}


def week_of(store, command):
    """Return the week that a command asks about, this one if it names none."""
    return whole_number(command.get("week", store.this_week), least=0)


def usage(store, command):
    found = store.usage(week_of(store, command))
    return {"rooms": [
        {"room": room.name, "minutes": minutes} for room, minutes in found
    ]}


def now(store, command):
    store.set_now(whole_number(command.get("time"), least=store.now))
    return {}


def set_hours(store, command):
    opening = whole_number(command.get("open"), least=0)
    closing = whole_number(
        command.get("close"), least=opening + 1, most=MINUTES_PER_DAY
    )
    return asdict(store.set_hours(Hours(opening, closing)))


def set_gap(store, command):
    minutes = whole_number(command.get("minutes"), least=0)
    return {"minutes": store.set_gap(command["room"], minutes)}


def minutes_or_null(command, least):
    """Return the minutes that set a limit, or None for null, which lifts it."""
    # A default that is refused: only an explicit null lifts the limit.
    minutes = command.get("minutes", "left out")
    if minutes is None:
        return None
    return whole_number(minutes, least=least)


def set_quota(store, command):
    minutes = minutes_or_null(command, least=0)
    return {"minutes": store.set_quota(command["person"], minutes)}


def rename_person(store, command):
    store.rename_person(command["person"], command["name"])
    return {}


def confirm(store, command):
    store.confirm(command["booking"])
    return {}


def set_confirm(store, command):
    minutes = minutes_or_null(command, least=1)
    return {"minutes": store.set_confirm(minutes)}


class Command(NamedTuple):
    run: Callable
    # For a command that only reads: the field of its answer that is a list.
    list_field: Optional[str] = None


COMMANDS = {
    "add_room": Command(add_room),
    "join": Command(join),
    "remove_room": Command(remove_room),
    "book": Command(book),
    "move": Command(move),
    "swap": Command(swap),
    "cancel": Command(cancel),
    "book_series": Command(book_series),
    "cancel_series": Command(cancel_series),
    "cancel_waiting": Command(cancel_waiting),
    "bookings": Command(bookings, list_field="bookings"),
    "plan": Command(plan, list_field="bookings"),
    "waiting": Command(waiting, list_field="waiting"),
    "rooms": Command(rooms, list_field="rooms"),
    "free": Command(free, list_field="free"),
    "usage": Command(usage, list_field="rooms"),
    "messages": Command(messages, list_field="messages"),
    "find": Command(find),
    "block": Command(block),
    "unblock": Command(unblock),
    "blocks": Command(blocks, list_field="blocks"),
    "set_hours": Command(set_hours),
    "set_gap": Command(set_gap),
    "set_quota": Command(set_quota),
    "rename_person": Command(rename_person),
    "now": Command(now),
    "confirm": Command(confirm),
    "set_confirm": Command(set_confirm),
}


def find_command(name):
    if not isinstance(name, str) or name not in COMMANDS:
        raise Refused("unknown_command")
    return COMMANDS[name]


def run_limited(store, command, known):
    """Run a command, cutting its list down to `first` entries if asked to."""
    if known.list_field is None or "first" not in command:
        return known.run(store, command)
    first = whole_number(command["first"], least=1)
    fields = known.run(store, command)
    fields[known.list_field] = fields[known.list_field][:first]
    return fields


def run_named(store, command):
    """Run the command named by `do` and return the fields of its answer.

    A command named set_... returns the value valid until then, which is
    answered as `before`.

    Every command that is accepted is followed by a try to book what waits.
    """
    name = command.get("do")
    known = find_command(name)
    with store.sending_messages():
        fields = run_limited(store, command, known)
        store.book_waiting()
    return {"before": fields} if name.startswith("set_") else fields


def answer(store, command):
    try:
        return {"ok": True, **run_named(store, command)}
    except Refused as refusal:
        return {"ok": False, "error": refusal.code}
