"""The commands. Each takes the store and the command, and returns the fields of an accepted answer."""

from dataclasses import asdict

from refusal import Refused
from store import MINUTES_PER_DAY, MINUTES_PER_WEEK, Hours
from values import different_names, new_room_name, true_or_false, whole_number, whole_number_or_null


def reads_list(field, read):
    """A command that only reads and answers a list in `field`: it can carry `first`."""

    def run(store, command):
        first = whole_number(command["first"], 1) if "first" in command else None
        fields = read(store, command)
        return {**fields, field: fields[field][:first]}

    return run


def now(store, command):
    store.set_now(whole_number(command.get("time"), store.now))
    return {}


def add_room(store, command):
    name = new_room_name(command["room"])
    store.add_room(name, whole_number(command.get("seats"), 1))
    return {}


def join(store, command):
    name = new_room_name(command["room"])
    store.join(name, different_names(command.get("parts"), 2))
    return {}


def remove_room(store, command):
    store.remove_room(command.get("room"))
    return {}


def span(command):
    """The start and end of the time that a command gives to a booking or a block."""
    start = whole_number(command.get("start"), 0)
    return start, whole_number(command.get("end"), start + 1)


def placed(store, numbers, **fields):
    """The answer of every command that gives bookings a place and time: its own fields and `minutes`."""
    return {**fields, "minutes": store.minutes_of_persons(numbers)}


def wanted_booking(command):
    """The room, start, end, person and number of people that a command asks a new booking for."""
    start, end = span(command)
    people = whole_number(command.get("people", 1), 1)
    return command["room"], start, end, command["person"], people


def book(store, command):
    wanted = wanted_booking(command)
    wait = true_or_false(command.get("wait", False))
    try:
        number = store.book(*wanted)
    except Refused as refused:
        if not wait or refused.code != "taken":
            raise
        return {"waiting": store.wait(*wanted)}
    return placed(store, [number], booking=number)


def repeated(start, end, every, times):
    """The span from `start` to `end` and its repetitions, `every` days apart, `times` spans in all."""
    step = every * MINUTES_PER_DAY
    return ((start + i * step, end + i * step) for i in range(times))


def book_series(store, command):
    room, start, end, person, people = wanted_booking(command)
    every = whole_number(command.get("every"), 1)
    times = whole_number(command.get("times"), 1)
    series, numbers = store.book_series(room, repeated(start, end, every, times), person, people)
    return placed(store, numbers, series=series, bookings=numbers)


def cancel_series(store, command):
    return {"cancelled": store.cancel_series(command.get("series"))}


def move(store, command):
    start, end = span(command)
    number = command.get("booking")
    store.move(number, command.get("room"), start, end)
    return placed(store, [number])


def swap(store, command):
    first, second = command.get("first"), command.get("second")
    if type(first) is int and type(second) is int and first == second:
        raise Refused("bad_value")
    store.swap(first, second)
    return placed(store, [first, second])


def set_hours(store, command):
    opening = whole_number(command.get("open"), 0)
    closing = whole_number(command.get("close"), opening + 1, MINUTES_PER_DAY)
    return {"before": asdict(store.set_hours(Hours(opening, closing)))}


def set_gap(store, command):
    gap = whole_number(command.get("minutes"), 0)
    return {"before": store.set_gap(command.get("room"), gap)}


def set_quota(store, command):
    minutes = whole_number_or_null(command, "minutes", 0)
    return {"before": store.set_quota(command.get("person"), minutes)}


def set_confirm(store, command):
    return {"before": store.set_confirm(whole_number_or_null(command, "minutes", 1))}


def rename_person(store, command):
    if "name" not in command:
        raise Refused("bad_value")
    store.rename_person(command.get("person"), command["name"])
    return {}


def confirm(store, command):
    store.confirm(command.get("booking"))
    return {}


def cancel(store, command):
    store.cancel(command.get("booking"))
    return {}


def cancel_waiting(store, command):
    store.cancel_waiting(command.get("waiting"))
    return {}


def block(store, command):
    start, end = span(command)
    return {"block": store.block(command.get("room"), start, end)}


def unblock(store, command):
    store.unblock(command.get("block"))
    return {}


def blocks(store, command):
    found = store.blocks_in(command.get("room"))
    return {"blocks": [{"block": b.number, "start": b.start, "end": b.end} for b in found]}


def waiting(store, command):
    found = store.waiting_in(command.get("room"))
    return {"waiting": [listed("waiting", r) for r in found]}


def listed(kind, claim):
    """A booking or waiting request as the list of its room shows it, its number in the field `kind`."""
    return {kind: claim.number, "start": claim.start, "end": claim.end, "person": claim.person, "people": claim.people}


def bookings(store, command):
    found = store.bookings_in(command["room"])
    return {"bookings": [listed("booking", b) for b in found]}


def messages(store, command):
    found = store.messages_to(command.get("person"))
    items = [{"kind": m.kind, "booking": m.booking.number, "room": m.booking.room, "start": m.booking.start, "end": m.booking.end}
             for m in found]
    return {"messages": items}


def day_of(store, command):
    """The day that a command names, or that of the present time."""
    return whole_number(command.get("day", store.now // MINUTES_PER_DAY), 0)


def week_of(store, command):
    """The week that a command names, or that of the present time."""
    return whole_number(command.get("week", store.now // MINUTES_PER_WEEK), 0)


def plan(store, command):
    found = store.bookings_on(day_of(store, command))
    return {"bookings": [{**listed("booking", b), "room": b.room, "confirmed": b.confirmed} for b in found]}


def usage(store, command):
    booked = store.usage(week_of(store, command))
    return {"rooms": [{"room": name, "minutes": minutes} for name, minutes in booked]}


def free(store, command):
    day = day_of(store, command)
    stretches = store.free(command.get("room"), day)
    return {"free": [{"start": start, "end": end} for start, end in stretches]}


def find(store, command):
    people = whole_number(command.get("people"), 1)
    minutes = whole_number(command.get("minutes"), 1)
    room, start = store.find(people, minutes, day_of(store, command))
    return {"room": room, "start": start}


def rooms(store, command):
    return {"rooms": [{"room": r.name, "seats": r.seats} for r in store.rooms()]}


COMMANDS = {
    "now": now,
    "add_room": add_room,
    "join": join,
    "remove_room": remove_room,
    "book": book,
    "move": move,
    "swap": swap,
    "cancel": cancel,
    "book_series": book_series,
    "cancel_series": cancel_series,
    "find": find,
    "set_hours": set_hours,
    "set_gap": set_gap,
    "set_quota": set_quota,
    "rename_person": rename_person,
    "set_confirm": set_confirm,
    "confirm": confirm,
    "cancel_waiting": cancel_waiting,
    "block": block,
    "unblock": unblock,
    "blocks": reads_list("blocks", blocks),
    "waiting": reads_list("waiting", waiting),
    "bookings": reads_list("bookings", bookings),
    "rooms": reads_list("rooms", rooms),
    "plan": reads_list("bookings", plan),
    "usage": reads_list("rooms", usage),
    "free": reads_list("free", free),
    "messages": reads_list("messages", messages),
}
