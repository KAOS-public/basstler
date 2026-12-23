"""The commands: what each does and what its answer holds.

To add a command, write a function (state, command) -> answer fields and enter
it in COMMANDS. See REQUIREMENTS.md for the rules that new commands must obey.
"""
from dataclasses import dataclass
from typing import Callable, Optional

from errors import Refused
from values import (confirm_minutes, count_of_at_least_one, day_of, list_limit,
                    new_room_name, number_from_zero, opening_hours, part_names,
                    quota_minutes, time_not_before, time_span, two_different,
                    week_of)


def add_room(state, command):
    name = new_room_name(command["room"])
    state.add_room(name, count_of_at_least_one(command["seats"]))
    return {}


def join(state, command):
    name = new_room_name(command["room"])
    state.join(name, part_names(command["parts"]))
    return {}


def remove_room(state, command):
    state.remove_room(command["room"])
    return {}


def book(state, command):
    wanted = wanted_booking(command)
    try:
        booking = state.book(*wanted)
    except Refused as refusal:
        if refusal.code != "taken" or command.get("wait") is not True:
            raise
        return {"waiting": state.add_waiting(*wanted)}
    return {"booking": booking.number, **booked_minutes(state, [booking])}


def book_series(state, command):
    wanted = wanted_booking(command)
    every = count_of_at_least_one(command["every"])
    times = count_of_at_least_one(command["times"])
    series, placed = state.book_series(*wanted, every, times)
    numbers = sorted((booking.number for booking in placed), reverse=True)
    return {"series": series, "bookings": numbers,
            **booked_minutes(state, placed)}


def wanted_booking(command):
    """Room, start, end, person and people of a command that books."""
    start, end = time_span(command["start"], command["end"])
    people = count_of_at_least_one(command.get("people", 1))
    return command["room"], start, end, command["person"], people


def move(state, command):
    start, end = time_span(command["start"], command["end"])
    booking = state.move(command["booking"], command["room"], start, end)
    return booked_minutes(state, [booking])


def swap(state, command):
    first, second = two_different(command["first"], command["second"])
    return booked_minutes(state, state.swap(first, second))


def booked_minutes(state, placed):
    """The `minutes` of an answer; every command that places bookings adds it."""
    persons = {booking.person for booking in placed}
    return {"minutes": state.minutes_booked_by(persons)}


def rename_person(state, command):
    state.rename_person(command["person"], command["name"])
    return {}


def confirm(state, command):
    state.confirm(command["booking"])
    return {}


def cancel(state, command):
    state.cancel(command["booking"])
    return {}


def cancel_series(state, command):
    return {"cancelled": state.cancel_series(command["series"])}


def cancel_waiting(state, command):
    state.cancel_waiting(command["waiting"])
    return {}


def block(state, command):
    start, end = time_span(command["start"], command["end"])
    return {"block": state.block(command["room"], start, end)}


def unblock(state, command):
    state.unblock(command["block"])
    return {}


def now(state, command):
    state.advance_to(time_not_before(command["time"], state.now))
    return {}


def set_hours(state, command):
    opens, closes = opening_hours(command["open"], command["close"])
    before = state.set_hours(opens, closes)
    return {"before": {"open": before.opens, "close": before.closes}}


def set_gap(state, command):
    minutes = number_from_zero(command["minutes"])
    return {"before": state.set_gap(command["room"], minutes)}


def set_quota(state, command):
    minutes = quota_minutes(command["minutes"])
    return {"before": state.set_quota(command["person"], minutes)}


def set_confirm(state, command):
    minutes = confirm_minutes(command["minutes"])
    return {"before": state.set_confirm(minutes)}


def bookings(state, command):
    room = command["room"]
    state.require_room(room)
    by_start = sorted(state.bookings_in(room), key=lambda b: b.start)
    return {"bookings": [booking_entry(b) for b in by_start]}


def booking_entry(booking):
    return {"booking": booking.number, **time_and_persons(booking)}


def plan(state, command):
    day = day_of(command, state.now)
    rooms_in_order = [r.name for r in in_list_order(state.rooms())]
    by_start_and_room = sorted(
        state.bookings_on(day),
        key=lambda b: (b.start, rooms_in_order.index(b.room)))
    return {"bookings": [plan_entry(b) for b in by_start_and_room]}


def plan_entry(booking):
    return {**booking_entry(booking), "room": booking.room,
            "confirmed": booking.confirmed}


def waiting(state, command):
    room = command["room"]
    state.require_room(room)
    newest_first = reversed(state.waiting_for(room))
    return {"waiting": [waiting_entry(r) for r in newest_first]}


def waiting_entry(request):
    return {"waiting": request.number, **time_and_persons(request)}


def time_and_persons(wanted):
    """What the lists of bookings and of waiting requests both tell."""
    return {
        "start": wanted.start,
        "end": wanted.end,
        "person": wanted.person,
        "people": wanted.people,
    }


def blocks(state, command):
    room = command["room"]
    state.require_room(room)
    newest_first = reversed(state.blocks_of(room))
    return {"blocks": [block_entry(b) for b in newest_first]}


def block_entry(block):
    return {"block": block.number, "start": block.start, "end": block.end}


def messages(state, command):
    sent = state.messages_to(command["person"])
    return {"messages": [message_entry(m) for m in sent]}


def message_entry(message):
    booking = message.booking
    return {
        "kind": message.kind,
        "booking": booking.number,
        "room": booking.room,
        "start": booking.start,
        "end": booking.end,
    }


def free(state, command):
    day = day_of(command, state.now)
    stretches = state.free_times(command["room"], day)
    return {"free": [{"start": start, "end": end} for start, end in stretches]}


def find(state, command):
    people = count_of_at_least_one(command["people"])
    minutes = count_of_at_least_one(command["minutes"])
    day = day_of(command, state.now)
    openings = [(start, room.name)
                for room in in_list_order(state.rooms()) if room.seats >= people
                for start in state.free_starts(room.name, day, minutes)]
    if not openings:
        raise Refused("nothing_free")
    # Of equally early openings, min takes the first: the order of the rooms.
    start, room = min(openings, key=lambda opening: opening[0])
    return {"room": room, "start": start}


def rooms(state, command):
    return {"rooms": room_list(state.rooms(), "seats", lambda r: r.seats)}


def usage(state, command):
    week = week_of(command, state.now)
    return {"rooms": room_list(state.rooms(), "minutes",
                               lambda r: state.minutes_used(r.name, week))}


def room_list(rooms, field, value_of):
    """The list of rooms for an answer; every answer that lists rooms uses it.

    Each entry has the name of the room and, as `field`, its `value_of(room)`.
    """
    return [{"room": r.name, field: value_of(r)} for r in in_list_order(rooms)]


def in_list_order(rooms):
    """The rooms sorted as every list of rooms is: most seats first, then name."""
    return sorted(rooms, key=lambda r: (-r.seats, r.name))


@dataclass(frozen=True)
class Command:
    run: Callable
    # For a command that only reads: the answer's list, which `first` shortens.
    list_field: Optional[str] = None


COMMANDS = {
    "add_room": Command(add_room),
    "block": Command(block),
    "blocks": Command(blocks, list_field="blocks"),
    "book": Command(book),
    "book_series": Command(book_series),
    "cancel": Command(cancel),
    "cancel_series": Command(cancel_series),
    "cancel_waiting": Command(cancel_waiting),
    "confirm": Command(confirm),
    "find": Command(find),
    "free": Command(free, list_field="free"),
    "join": Command(join),
    "messages": Command(messages, list_field="messages"),
    "move": Command(move),
    "now": Command(now),
    "plan": Command(plan, list_field="bookings"),
    "bookings": Command(bookings, list_field="bookings"),
    "remove_room": Command(remove_room),
    "rename_person": Command(rename_person),
    "rooms": Command(rooms, list_field="rooms"),
    "set_confirm": Command(set_confirm),
    "set_gap": Command(set_gap),
    "set_hours": Command(set_hours),
    "set_quota": Command(set_quota),
    "swap": Command(swap),
    "unblock": Command(unblock),
    "usage": Command(usage, list_field="rooms"),
    "waiting": Command(waiting, list_field="waiting"),
}


def find_command(name):
    if not isinstance(name, str) or name not in COMMANDS:
        raise Refused("unknown_command")
    return COMMANDS[name]


def run_command(state, command):
    found = find_command(command.get("do"))
    if found.list_field is None:
        fields = found.run(state, command)
    else:
        fields = run_listing(found, state, command)
    # Reached only if the command was accepted: a refusal raises above.
    state.book_waiting()
    state.send_messages()
    return fields


def run_listing(found, state, command):
    """Runs a command that only reads; `first` shortens its list."""
    limit = list_limit(command)
    fields = found.run(state, command)
    fields[found.list_field] = fields[found.list_field][:limit]
    return fields


def answer(state, command):
    try:
        return {"ok": True, **run_command(state, command)}
    except Refused as refusal:
        return {"ok": False, "error": refusal.code}
