"""The commands: each takes the store and the command and answers it.

The order of errors is: unknown_command, bad_value, unknown_room,
unknown_booking, unknown_series, unknown_waiting, unknown_block, exists,
past, too_small, outside_hours, blocked, over_quota, taken, nothing_free. So a
command checks its values first.
"""

from errors import Refused
from values import (clock_time, confirm_minutes, count, day_or_week,
                    gap_minutes, list_limit, new_room_name, opening_hours,
                    quota_minutes, room_parts, switch, time_span,
                    two_bookings)


def now(store, command):
    store.set_now(clock_time(command.get("time"), store.now))
    return {}


def add_room(store, command):
    name = new_room_name(command["room"])
    store.add_room(name, count(command.get("seats")))
    return {}


def join(store, command):
    name = new_room_name(command["room"])
    store.join_rooms(name, room_parts(command.get("parts")))
    return {}


def remove_room(store, command):
    store.remove_room(command["room"])
    return {}


def booking_wish(command):
    """What `book` and `book_series` ask to be booked, its values checked."""
    start, end = time_span(command["start"], command["end"])
    people = count(command.get("people", 1))
    return {"room": command["room"], "start": start, "end": end,
            "person": command["person"], "people": people}


def book(store, command):
    wish = booking_wish(command)
    wait = switch(command, "wait")
    try:
        number = store.book(**wish)
    except Refused as refusal:
        if not wait or refusal.code != "taken":
            raise
        return {"waiting": store.waiting.add(**wish)}, []
    return {"booking": number}, [number]


def book_series(store, command):
    wish = booking_wish(command)
    every = count(command.get("every"))
    times = count(command.get("times"))
    series, numbers = store.book_series(**wish, every=every, times=times)
    return {"series": series, "bookings": numbers}, numbers


def move(store, command):
    start, end = time_span(command["start"], command["end"])
    store.move(command["booking"], command["room"], start, end)
    return {}, [command["booking"]]


def swap(store, command):
    first, second = two_bookings(command["first"], command["second"])
    store.swap(first, second)
    return {}, [first, second]


def rename_person(store, command):
    store.rename_person(command["person"], command["name"])
    return {}


def confirm(store, command):
    store.confirm(command["booking"])
    return {}


def cancel(store, command):
    store.cancel(command["booking"])
    return {}


def cancel_series(store, command):
    return {"cancelled": store.cancel_series(command["series"])}


def cancel_waiting(store, command):
    store.waiting.remove(command["waiting"])
    return {}


def block(store, command):
    start, end = time_span(command["start"], command["end"])
    return {"block": store.block(command["room"], start, end)}


def unblock(store, command):
    store.blocks.remove(command["block"])
    return {}


def list_entry(kind, number, wish):
    """A booking or waiting request as an entry of the list of its room."""
    return {kind: number, "start": wish.start, "end": wish.end,
            "person": wish.person, "people": wish.people}


def bookings(store, command):
    entries = [list_entry("booking", b.number, b)
               for b in store.bookings_in(command["room"])]
    return {"bookings": entries}


def plan(store, command):
    day = day_or_week(command, "day", store.now)
    entries = [{**list_entry("booking", b.number, b),
                "room": b.room, "confirmed": b.confirmed}
               for b in store.bookings_on(day)]
    return {"bookings": entries}


def waiting(store, command):
    entries = [list_entry("waiting", number, request)
               for number, request in store.waiting_in(command["room"])]
    return {"waiting": entries}


def blocks(store, command):
    entries = [{"block": number, "start": b.start, "end": b.end}
               for number, b in store.blocks_in(command["room"])]
    return {"blocks": entries}


def rooms(store, command):
    return {"rooms": [{"room": r.name, "seats": r.seats} for r in store.rooms()]}


def usage(store, command):
    week = day_or_week(command, "week", store.now)
    return {"rooms": [{"room": name, "minutes": minutes}
                      for name, minutes in store.usage(week)]}


def free(store, command):
    day = day_or_week(command, "day", store.now)
    spans = store.free_times(command["room"], day)
    return {"free": [{"start": start, "end": end} for start, end in spans]}


def find(store, command):
    people = count(command.get("people"))
    minutes = count(command.get("minutes"))
    day = day_or_week(command, "day", store.now)
    room, start = store.earliest_free(people, minutes, day)
    return {"room": room, "start": start}


def messages(store, command):
    return {"messages": store.mailbox.sent_to(command["person"])}


def set_hours(store, command):
    opening, closing = opening_hours(command.get("open"), command.get("close"))
    return store.set_hours(opening, closing)


def set_gap(store, command):
    minutes = gap_minutes(command.get("minutes"))
    return store.set_gap(command["room"], minutes)


def set_quota(store, command):
    minutes = quota_minutes(command)
    return store.set_quota(command["person"], minutes)


def set_confirm(store, command):
    return store.set_confirm(confirm_minutes(command))


# Commands that set a value, all named `set_...`; each returns the value valid
# until then, which is answered as `before`.
SETTING = {"set_hours": set_hours, "set_gap": set_gap,
           "set_quota": set_quota, "set_confirm": set_confirm}
# Commands that give bookings a place and time; each returns its answer fields
# and the numbers of these bookings, and is answered with `minutes` too, unless
# there are none, as the request is only waiting.
PLACING = {"book": book, "book_series": book_series, "move": move,
           "swap": swap}
# Other commands that change something.
CHANGING = {"now": now, "add_room": add_room, "join": join, "remove_room": remove_room,
            "confirm": confirm,
            "cancel": cancel, "cancel_series": cancel_series,
            "cancel_waiting": cancel_waiting,
            "rename_person": rename_person,
            "block": block, "unblock": unblock}
# Commands that only read; their lists can be cut short with `first`.
READING = {"bookings": bookings, "rooms": rooms, "free": free,
           "messages": messages, "waiting": waiting,
           "blocks": blocks, "find": find, "usage": usage,
           "plan": plan}


def shortened(fields, limit):
    """The answer fields with every list cut to its first `limit` entries."""
    return {
        name: value[:limit] if isinstance(value, list) else value
        for name, value in fields.items()
    }


def with_minutes(store, fields, numbers):
    """The answer fields of a placing command, completed by `minutes`."""
    if not numbers:
        return fields
    return {**fields, "minutes": store.minutes_of_persons(numbers)}


def run(store, command):
    name = command["do"]
    if not isinstance(name, str):
        raise Refused("unknown_command")
    if name in SETTING:
        return {"before": SETTING[name](store, command)}
    if name in PLACING:
        return with_minutes(store, *PLACING[name](store, command))
    if name in CHANGING:
        return CHANGING[name](store, command)
    if name in READING:
        limit = list_limit(command)
        return shortened(READING[name](store, command), limit)
    raise Refused("unknown_command")


def answer(store, command):
    try:
        fields = run(store, command)
        # Here, so that this follows every accepted command, whatever it does.
        store.book_waiting()
        return {"ok": True, **fields}
    except Refused as refusal:
        return {"ok": False, "error": refusal.code}
    finally:
        # Here, so that every command, whatever it does, sends its messages.
        store.mailbox.deliver()
