"""The commands. A new one is a function marked with `@command`.

A command takes the store and the request and returns the fields of its
answer, or raises `Refused`. It checks its values (`bad_value`) before it
asks the store for anything, which keeps the order of errors.
"""
from dataclasses import asdict

from errors import TAKEN, UNKNOWN_COMMAND, Refused
from values import (MINUTES_PER_DAY, different_bookings, joined_parts,
                    new_room_name, opening_hours, optional_whole_number,
                    requested_day, requested_people, requested_week,
                    time_span, whole_number)

COMMANDS = {}


def command(name, list_field=None):
    """Register a command.

    A command that only reads and answers with a list names that field in
    `list_field`; it then accepts `first`.
    """
    def register(run):
        COMMANDS[name] = (run, list_field)
        return run
    return register


def answer(store, request):
    try:
        fields = _run(store, request)
    except Refused as refusal:
        return {"ok": False, "error": refusal.code}
    # Here, so that it follows every accepted command, whatever it is.
    store.book_waiting()
    store.send_messages()
    return {"ok": True, **fields}


def _run(store, request):
    name = request.get("do")
    if not isinstance(name, str) or name not in COMMANDS:
        raise Refused(UNKNOWN_COMMAND)
    run, list_field = COMMANDS[name]
    if list_field is None or "first" not in request:
        return run(store, request)
    first = whole_number(request["first"], at_least=1)
    fields = run(store, request)
    return {**fields, list_field: fields[list_field][:first]}


def _minutes(store, placed):
    """The field that every command which places bookings has to answer."""
    return {"minutes": store.minutes_booked_by_persons_of(placed)}


@command("now")
def now(store, request):
    store.advance_to(whole_number(request["time"], at_least=store.now))
    return {}


@command("add_room")
def add_room(store, request):
    name = new_room_name(request["room"])
    store.add_room(name, whole_number(request["seats"], at_least=1))
    return {}


@command("join")
def join(store, request):
    name = new_room_name(request["room"])
    store.join_rooms(name, joined_parts(request["parts"]))
    return {}


@command("remove_room")
def remove_room(store, request):
    store.remove_room(request["room"])
    return {}


@command("rooms", list_field="rooms")
def rooms(store, request):
    return {"rooms": [
        {"room": room.name, "seats": room.seats} for room in store.rooms()
    ]}


@command("usage", list_field="rooms")
def usage(store, request):
    week = requested_week(request, store.now)
    return {"rooms": [
        {"room": room, "minutes": minutes}
        for room, minutes in store.usage(week)
    ]}


@command("set_hours")
def set_hours(store, request):
    opening, closing = opening_hours(request["open"], request["close"])
    return {"before": asdict(store.set_hours(opening, closing))}


@command("set_gap")
def set_gap(store, request):
    minutes = whole_number(request["minutes"], at_least=0)
    return {"before": store.set_gap(request["room"], minutes)}


@command("set_quota")
def set_quota(store, request):
    minutes = optional_whole_number(request["minutes"], at_least=0)
    return {"before": store.set_quota(request["person"], minutes)}


@command("rename_person")
def rename_person(store, request):
    store.rename_person(request["person"], request["name"])
    return {}


@command("set_confirm")
def set_confirm(store, request):
    minutes = optional_whole_number(request["minutes"], at_least=1)
    return {"before": store.set_confirm(minutes)}


@command("confirm")
def confirm(store, request):
    store.confirm(request["booking"])
    return {}


@command("book")
def book(store, request):
    start, end = time_span(request["start"], request["end"])
    people = requested_people(request)
    wanted = request["room"], start, end, request["person"], people
    try:
        booking = store.book(*wanted)
    except Refused as refusal:
        if refusal.code != TAKEN or request.get("wait") is not True:
            raise
        return {"waiting": store.add_waiting(*wanted)}
    return {"booking": booking.number, **_minutes(store, [booking])}


@command("book_series")
def book_series(store, request):
    start, end = time_span(request["start"], request["end"])
    people = requested_people(request)
    every = whole_number(request["every"], at_least=1)
    times = whole_number(request["times"], at_least=1)
    # A generator, so that a refusal ends even a very long series early.
    shifts = (turn * every * MINUTES_PER_DAY for turn in range(times))
    spans = ((start + shift, end + shift) for shift in shifts)
    series, booked = store.book_series(
        request["room"], spans, request["person"], people)
    return {"series": series, "bookings": [b.number for b in booked],
            **_minutes(store, booked)}


@command("move")
def move(store, request):
    start, end = time_span(request["start"], request["end"])
    booking = store.move(request["booking"], request["room"], start, end)
    return _minutes(store, [booking])


@command("swap")
def swap(store, request):
    # Here `first` is a booking; the command has no list that it could cut.
    wanted = different_bookings(request["first"], request["second"])
    return _minutes(store, store.swap(*wanted))


@command("cancel")
def cancel(store, request):
    store.cancel(request["booking"])
    return {}


@command("cancel_series")
def cancel_series(store, request):
    return {"cancelled": store.cancel_series(request["series"])}


@command("cancel_waiting")
def cancel_waiting(store, request):
    store.cancel_waiting(request["waiting"])
    return {}


@command("block")
def block(store, request):
    start, end = time_span(request["start"], request["end"])
    return {"block": store.add_block(request["room"], start, end)}


@command("unblock")
def unblock(store, request):
    store.end_block(request["block"])
    return {}


@command("blocks", list_field="blocks")
def blocks(store, request):
    return {"blocks": [
        {"block": number, "start": b.start, "end": b.end}
        for number, b in store.blocks_in(request["room"])
    ]}


@command("waiting", list_field="waiting")
def waiting(store, request):
    return {"waiting": [
        {"waiting": number, "start": b.start, "end": b.end,
         "person": b.person, "people": b.people}
        for number, b in store.waiting_for(request["room"])
    ]}


def _booking_fields(booking):
    """What every list of bookings tells about each of them."""
    return {"booking": booking.number, "start": booking.start,
            "end": booking.end, "person": booking.person,
            "people": booking.people}


@command("bookings", list_field="bookings")
def bookings(store, request):
    return {"bookings": [
        _booking_fields(b) for b in store.bookings_in(request["room"])
    ]}


@command("plan", list_field="bookings")
def plan(store, request):
    day = requested_day(request, store.now)
    return {"bookings": [
        {**_booking_fields(b), "room": b.room, "confirmed": b.confirmed}
        for b in store.bookings_on(day)
    ]}


@command("messages", list_field="messages")
def messages(store, request):
    return {"messages": [
        asdict(message) for message in store.messages_to(request["person"])
    ]}


@command("free", list_field="free")
def free(store, request):
    day = requested_day(request, store.now)
    return {"free": [
        {"start": start, "end": end}
        for start, end in store.free_times(request["room"], day)
    ]}


@command("find")
def find(store, request):
    people = whole_number(request["people"], at_least=1)
    minutes = whole_number(request["minutes"], at_least=1)
    day = requested_day(request, store.now)
    room, start = store.earliest_free(people, minutes, day)
    return {"room": room, "start": start}
