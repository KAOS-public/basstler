"""One function per command, and the dispatch from `do` to them.

A command function returns the fields of an accepted answer or raises Refused.
One that gives bookings a place and time belongs in PLACING and returns those
bookings too, so that its answer gets `minutes`.
It checks in the order the errors are answered: bad_value, unknown_room,
unknown_booking, unknown_series, unknown_waiting, unknown_block, exists, past,
too_small, outside_hours, blocked, over_quota, taken, nothing_free.

After every accepted command the waiting requests are tried; `answer` does that
for all commands.

A `day` or `week` of a command is read with day_number or week_number.
"""
from dataclasses import asdict

from refusal import Refused
from values import (day_number, new_room_name, opening_hours, part_names,
                    minutes_or_none, people_count, repeated_spans, time_span,
                    week_number, whole_number)


def now(store, command):
    store.set_now(whole_number(command.get("time"), least=store.now))
    return {}


def add_room(store, command):
    seats = whole_number(command.get("seats"), least=1)
    store.add_room(new_room_name(command["room"]), seats)
    return {}


def join(store, command):
    parts = part_names(command.get("parts"))
    store.join_rooms(new_room_name(command["room"]), parts)
    return {}


def remove_room(store, command):
    store.remove_room(command["room"])
    return {}


def rename_person(store, command):
    store.rename_person(command["person"], command["name"])
    return {}


def book(store, command):
    start, end = time_span(command["start"], command["end"])
    people = people_count(command)
    request = command["room"], start, end, command["person"], people
    try:
        booking = store.book(*request)
    except Refused as refusal:
        if str(refusal) != "taken" or command.get("wait") is not True:
            raise
        return {"waiting": store.wait(*request)}, []
    return {"booking": booking.number}, [booking]


def book_series(store, command):
    start, end = time_span(command["start"], command["end"])
    people = people_count(command)
    every = whole_number(command.get("every"), least=1)
    times = whole_number(command.get("times"), least=1)
    series, booked = store.book_series(
        command["room"], repeated_spans(start, end, every, times),
        command["person"], people)
    numbers = [booking.number for booking in booked]
    return {"series": series, "bookings": numbers}, booked


def move(store, command):
    start, end = time_span(command["start"], command["end"])
    booking = store.move(command.get("booking"), command["room"], start, end)
    return {}, [booking]


def swap(store, command):
    first, second = command.get("first"), command.get("second")
    # Only a number can name a booking; 1 and 1.0 name the same one.
    if isinstance(first, (int, float)) and first == second:
        raise Refused("bad_value")
    return {}, store.swap(first, second)


def confirm(store, command):
    store.confirm(command.get("booking"))
    return {}


def cancel(store, command):
    store.cancel(command["booking"])
    return {}


def cancel_series(store, command):
    return {"cancelled": store.cancel_series(command.get("series"))}


def cancel_waiting(store, command):
    store.cancel_waiting(command.get("waiting"))
    return {}


def block(store, command):
    start, end = time_span(command["start"], command["end"])
    return {"block": store.block(command["room"], start, end)}


def unblock(store, command):
    store.unblock(command.get("block"))
    return {}


def set_hours(store, command):
    opening, closing = opening_hours(command.get("open"), command.get("close"))
    return asdict(store.set_hours(opening, closing))


def set_gap(store, command):
    minutes = whole_number(command.get("minutes"), least=0)
    return store.set_gap(command["room"], minutes)


def set_quota(store, command):
    minutes = minutes_or_none(command, least=0)
    return store.set_quota(command["person"], minutes)


def set_confirm(store, command):
    return store.set_confirm(minutes_or_none(command, least=1))


def time_and_persons(booking):
    """What lists tell about a booking or a waiting request."""
    return {"start": booking.start, "end": booking.end,
            "person": booking.person, "people": booking.people}


def bookings(store, command):
    return {"bookings": [
        {"booking": b.number, **time_and_persons(b)}
        for b in store.bookings_in(command["room"])
    ]}


def waiting(store, command):
    return {"waiting": [
        {"waiting": number, **time_and_persons(request)}
        for number, request in store.waiting_in(command["room"])
    ]}


def blocks(store, command):
    return {"blocks": [
        {"block": number, "start": b.start, "end": b.end}
        for number, b in store.blocks_in(command["room"])
    ]}


def free(store, command):
    day = day_number(command, store.now)
    return {"free": [
        {"start": start, "end": end}
        for start, end in store.free_times(command["room"], day)
    ]}


def plan(store, command):
    day = day_number(command, store.now)
    return {"bookings": [
        {"booking": b.number, "room": b.room, **time_and_persons(b),
         "confirmed": confirmed}
        for b, confirmed in store.day_plan(day)
    ]}


def find(store, command):
    people = whole_number(command.get("people"), least=1)
    minutes = whole_number(command.get("minutes"), least=1)
    day = day_number(command, store.now)
    room, start = store.earliest_free(people, minutes, day)
    return {"room": room, "start": start}


def usage(store, command):
    week = week_number(command, store.now)
    return {"rooms": [
        {"room": room, "minutes": minutes}
        for room, minutes in store.usage(week)
    ]}


def messages(store, command):
    return {"messages": store.outbox.sent_to(command["person"])}


def rooms(store, command):
    return {"rooms": [
        {"room": r.name, "seats": r.seats} for r in store.rooms()
    ]}


CHANGING = {"now": now, "add_room": add_room, "join": join,
            "remove_room": remove_room, "cancel": cancel, "cancel_series": cancel_series,
            "cancel_waiting": cancel_waiting,
            "block": block, "unblock": unblock, "confirm": confirm,
            "rename_person": rename_person}
# The commands that give bookings a place and time, all of them.
PLACING = {"book": book, "book_series": book_series, "move": move,
           "swap": swap}
# Commands that only read and answer with single values, not with lists.
ASKING = {"find": find}
# The `set_` commands, all of them: each returns the value that was valid until
# then, which is answered as `before`.
SETTING = {"set_hours": set_hours, "set_gap": set_gap,
           "set_quota": set_quota, "set_confirm": set_confirm}
# Commands that only read and answer with lists; all of them accept `first`.
LISTING = {"blocks": blocks, "bookings": bookings, "free": free,
           "messages": messages, "plan": plan, "rooms": rooms,
           "usage": usage, "waiting": waiting}


def list_command(run, store, command):
    """Runs a listing command and cuts its lists down to `first` entries."""
    first = None
    if "first" in command:
        first = whole_number(command["first"], least=1)
    fields = run(store, command)
    return {name: value[:first] if isinstance(value, list) else value
            for name, value in fields.items()}


def place_command(run, store, command):
    """Runs a placing command and adds `minutes` to its answer.

    A command that only made a request wait has placed nothing and gets none.
    """
    fields, placed = run(store, command)
    if not placed:
        return fields
    return {**fields, "minutes": store.minutes_of_persons(placed)}


def run_command(store, command):
    name = command.get("do")
    if not isinstance(name, str):
        raise Refused("unknown_command")
    if name in LISTING:
        return list_command(LISTING[name], store, command)
    if name in PLACING:
        return place_command(PLACING[name], store, command)
    if name in ASKING:
        return ASKING[name](store, command)
    if name in CHANGING:
        return CHANGING[name](store, command)
    if name in SETTING:
        return {"before": SETTING[name](store, command)}
    raise Refused("unknown_command")


def answer(store, command):
    try:
        fields = run_command(store, command)
        store.book_waiting()
        return {"ok": True, **fields}
    except Refused as refusal:
        return {"ok": False, "error": str(refusal)}
    finally:
        # After the whole command, so that its messages can be put in order.
        store.outbox.send()
