"""Turns a command object into its answer object.

A handler returns the fields an accepted command answers with besides `ok`.
"""
from booking.errors import Refused


def add_room(building, command):
    building.add_room(command["room"], command["seats"])
    return {}


def remove_room(building, command):
    building.remove_room(command["room"])
    return {}


def rooms(building, command):
    return {"rooms": building.rooms()}


def set_hours(building, command):
    building.set_hours(command["open"], command["close"])
    return {}


def set_gap(building, command):
    building.set_gap(command["room"], command["minutes"])
    return {}


def set_quota(building, command):
    building.set_quota(command["person"], command["minutes"])
    return {}


def book(building, command):
    kind, number = building.book(
        command["room"], command["start"], command["end"], command["person"],
        command.get("people", 1), command.get("wait") is True)
    return {kind: number}


def book_series(building, command):
    series, numbers = building.book_series(
        command["room"], command["start"], command["end"], command["person"],
        command.get("people", 1), command["every"], command["times"])
    return {"series": series, "bookings": numbers}


def cancel_series(building, command):
    return {"cancelled": building.cancel_series(command["series"])}


def move(building, command):
    building.move(command["booking"], command["room"], command["start"],
                  command["end"])
    return {}


def swap(building, command):
    building.swap(command["first"], command["second"])
    return {}


def cancel(building, command):
    building.cancel(command["booking"])
    return {}


def block(building, command):
    number = building.block(command["room"], command["start"], command["end"])
    return {"block": number}


def unblock(building, command):
    building.unblock(command["block"])
    return {}


def bookings(building, command):
    return {"bookings": building.bookings(command["room"])}


def waiting(building, command):
    return {"waiting": building.waiting(command["room"])}


def cancel_waiting(building, command):
    building.cancel_waiting(command["waiting"])
    return {}


def messages(building, command):
    return {"messages": building.messages(command["person"])}


def free(building, command):
    return {"free": building.free(command["room"], command["day"])}


def find(building, command):
    room, start = building.find(command["people"], command["minutes"],
                                command["day"])
    return {"room": room, "start": start}


HANDLERS = {
    "add_room": add_room,
    "remove_room": remove_room,
    "rooms": rooms,
    "book": book,
    "move": move,
    "swap": swap,
    "cancel": cancel,
    "bookings": bookings,
    "set_hours": set_hours,
    "set_gap": set_gap,
    "set_quota": set_quota,
    "free": free,
    "messages": messages,
    "book_series": book_series,
    "cancel_series": cancel_series,
    "waiting": waiting,
    "cancel_waiting": cancel_waiting,
    "block": block,
    "unblock": unblock,
    "find": find,
}


def handler_for(name):
    # A `do` that is not text (a list, say) cannot be looked up in a dict.
    if not isinstance(name, str) or name not in HANDLERS:
        raise Refused("unknown_command")
    return HANDLERS[name]


def answer(building, command):
    try:
        handler = handler_for(command.get("do"))
        fields = handler(building, command)
    except Refused as refused:
        return {"ok": False, "error": refused.code}
    # Here, so that it follows every accepted command, also ones added later.
    building.admit_waiting()
    return {"ok": True, **fields}
