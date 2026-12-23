"""One function per command, and the table that names them.

A handler takes the store and the request and returns the fields of the answer
besides "ok". To refuse, it raises Refused. It must check in the order of
errors.ERROR_ORDER and change nothing before all checks have passed.
"""

from typing import Callable, NamedTuple

from errors import Refused
from fields import (
    check_hours,
    check_times,
    check_whole_number,
    check_whole_number_or_null,
    new_room_name,
    read_day,
    read_week,
)
from hours import MINUTES_PER_DAY, Hours
from spans import Span


class Command(NamedTuple):
    handler: Callable
    # For a command that only reads and answers with a list: the name of that
    # list. It makes the command accept `first`.
    list_field: str | None = None


def now(store, request):
    time = request["time"]
    check_whole_number(time, minimum=store.now)
    store.set_now(time)
    return {}


def add_room(store, request):
    name = new_room_name(request["room"])
    seats = request["seats"]
    check_whole_number(seats, minimum=1)
    store.add_room(name, seats)
    return {}


def join(store, request):
    name = new_room_name(request["room"])
    parts = request["parts"]
    if not isinstance(parts, list):
        raise Refused("bad_value")
    store.join_rooms(name, parts)
    return {}


def remove_room(store, request):
    store.remove_room(request["room"])
    return {}


def rooms(store, request):
    return {"rooms": describe_rooms(store.rooms())}


def describe_rooms(found):
    """Return a list of rooms for an answer. Every such list is made here."""
    return [
        {"room": room.name, "seats": room.seats} for room in sort_rooms(found)
    ]


def sort_rooms(found):
    """Return the rooms in the order that lists of rooms have."""
    return sorted(found, key=lambda room: (-room.seats, room.name))


def usage(store, request):
    used = store.minutes_used_in(read_week(request, store.now))
    return {
        "rooms": [
            {"room": room.name, "minutes": used[room.name]}
            for room in sort_rooms(store.rooms())
        ]
    }


def set_hours(store, request):
    hours = Hours(request["open"], request["close"])
    check_hours(hours.open, hours.close)
    return {"before": store.set_hours(hours)._asdict()}


def set_gap(store, request):
    minutes = request["minutes"]
    check_whole_number(minutes, minimum=0)
    return {"before": store.set_gap(request["room"], minutes)}


def set_quota(store, request):
    minutes = request["minutes"]
    check_whole_number_or_null(minutes, minimum=0)
    return {"before": store.set_quota(request["person"], minutes)}


def rename_person(store, request):
    store.rename_person(request["person"], request["name"])
    return {}


def set_confirm(store, request):
    minutes = request["minutes"]
    check_whole_number_or_null(minutes, minimum=1)
    return {"before": store.set_confirm(minutes)}


def read_booking(request):
    """Return the start, end and people of a command that books."""
    start, end = request["start"], request["end"]
    check_times(start, end)
    people = request.get("people", 1)
    check_whole_number(people, minimum=1)
    return start, end, people


def book(store, request):
    start, end, people = read_booking(request)
    wanted = (request["room"], start, end, request["person"], people)
    try:
        booking = store.book(*wanted)
    except Refused as refusal:
        if refusal.code != "taken" or request.get("wait") is not True:
            raise
        return {"waiting": store.waiting.add(*wanted)}
    return {"booking": booking.number, **count_minutes(store, [booking])}


def book_series(store, request):
    start, end, people = read_booking(request)
    every, times = request["every"], request["times"]
    check_whole_number(every, minimum=1)
    check_whole_number(times, minimum=1)
    series, booked = store.book_series(
        request["room"],
        repeat(Span(start, end), every, times),
        request["person"],
        people,
    )
    return {
        "series": series,
        "bookings": [booking.number for booking in booked],
        **count_minutes(store, booked),
    }


def repeat(first, every, times):
    """Yield the span `times` times, each `every` days after the one before."""
    period = every * MINUTES_PER_DAY
    for index in range(times):
        yield Span(first.start + index * period, first.end + index * period)


def move(store, request):
    start, end = request["start"], request["end"]
    check_times(start, end)
    booking = store.move(request["booking"], request["room"], start, end)
    return count_minutes(store, [booking])


def swap(store, request):
    first, second = request["first"], request["second"]
    if first == second:
        raise Refused("bad_value")
    return count_minutes(store, store.swap(first, second))


def count_minutes(store, placed):
    """Return the `minutes` field for the bookings given a place and time.

    Every command that does so puts this into its answer.
    """
    persons = {booking.person for booking in placed}
    return {"minutes": store.minutes_booked_by(persons)}


def confirm(store, request):
    store.confirm(request["booking"])
    return {}


def cancel(store, request):
    store.cancel(request["booking"])
    return {}


def cancel_series(store, request):
    return {"cancelled": store.cancel_series(request["series"])}


def cancel_waiting(store, request):
    store.waiting.remove(request["waiting"])
    return {}


def block(store, request):
    start, end = request["start"], request["end"]
    check_times(start, end)
    return {"block": store.block(request["room"], start, end).number}


def unblock(store, request):
    store.blocks.remove(request["block"])
    return {}


def blocks(store, request):
    found = store.blocks_in(request["room"])
    return {"blocks": [describe_block(entry) for entry in reversed(found)]}


def describe_block(block):
    return {"block": block.number, "start": block.start, "end": block.end}


def waiting(store, request):
    found = store.waiting_in(request["room"])
    return {"waiting": [describe(entry, "waiting") for entry in reversed(found)]}


def bookings(store, request):
    found = store.bookings_in(request["room"])
    by_start = sorted(found, key=lambda booking: booking.start)
    return {"bookings": [describe(booking, "booking") for booking in by_start]}


def plan(store, request):
    day = read_day(request, store.now)
    rooms_in_order = sort_rooms(store.rooms())
    rank = {room.name: index for index, room in enumerate(rooms_in_order)}
    found = sorted(
        store.bookings_on(day),
        key=lambda booking: (booking.start, rank[booking.room]),
    )
    return {"bookings": [describe_planned(store, entry) for entry in found]}


def describe_planned(store, booking):
    """Return the entry of a booking in the plan of a day."""
    return {
        **describe(booking, "booking"),
        "room": booking.room,
        "confirmed": store.is_confirmed(booking.number),
    }


def free(store, request):
    day = read_day(request, store.now)
    stretches = store.free_stretches(request["room"], day)
    return {"free": [stretch._asdict() for stretch in stretches]}


def find(store, request):
    people, minutes = request["people"], request["minutes"]
    check_whole_number(people, minimum=1)
    check_whole_number(minutes, minimum=1)
    day = read_day(request, store.now)
    openings = find_openings(store, people, minutes, day)
    if not openings:
        raise Refused("nothing_free")
    # Of equally early ones, min takes the first, so the order of rooms counts.
    start, room = min(openings, key=lambda opening: opening[0])
    return {"room": room, "start": start}


def find_openings(store, people, minutes, day):
    """Return (start, room name) for each room that can take such a booking.

    `start` is the earliest on that day. The rooms come in the order of lists
    of rooms.
    """
    openings = []
    for room in sort_rooms(store.rooms()):
        if room.seats < people:
            continue
        start = store.earliest_start(room.name, day, minutes)
        if start is not None:
            openings.append((start, room.name))
    return openings


def messages(store, request):
    sent = store.outbox.sent_to(request["person"])
    return {"messages": [message._asdict() for message in sent]}


def describe(booking, number_field):
    """Return the entry of a booking or waiting request in a list."""
    return {
        number_field: booking.number,
        "start": booking.start,
        "end": booking.end,
        "person": booking.person,
        "people": booking.people,
    }


COMMANDS = {
    "now": Command(now),
    "add_room": Command(add_room),
    "join": Command(join),
    "remove_room": Command(remove_room),
    "rooms": Command(rooms, list_field="rooms"),
    "usage": Command(usage, list_field="rooms"),
    "set_hours": Command(set_hours),
    "set_gap": Command(set_gap),
    "set_quota": Command(set_quota),
    "rename_person": Command(rename_person),
    "set_confirm": Command(set_confirm),
    "confirm": Command(confirm),
    "book": Command(book),
    "move": Command(move),
    "swap": Command(swap),
    "cancel": Command(cancel),
    "book_series": Command(book_series),
    "cancel_series": Command(cancel_series),
    "bookings": Command(bookings, list_field="bookings"),
    "plan": Command(plan, list_field="bookings"),
    "free": Command(free, list_field="free"),
    "find": Command(find),
    "messages": Command(messages, list_field="messages"),
    "waiting": Command(waiting, list_field="waiting"),
    "cancel_waiting": Command(cancel_waiting),
    "block": Command(block),
    "unblock": Command(unblock),
    "blocks": Command(blocks, list_field="blocks"),
}
