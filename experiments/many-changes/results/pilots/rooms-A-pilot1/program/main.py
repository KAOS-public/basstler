"""Reads one JSON command per line and answers each before reading the next."""

import json
import sys

from booking_system import BookingSystem, Refused

COMMANDS = {
    "add_room": BookingSystem.add_room,
    "join": BookingSystem.join,
    "rooms": BookingSystem.rooms,
    "remove_room": BookingSystem.remove_room,
    "now": BookingSystem.now,
    "set_hours": BookingSystem.set_hours,
    "set_gap": BookingSystem.set_gap,
    "set_quota": BookingSystem.set_quota,
    "rename_person": BookingSystem.rename_person,
    "book": BookingSystem.book,
    "book_series": BookingSystem.book_series,
    "move": BookingSystem.move,
    "swap": BookingSystem.swap,
    "set_confirm": BookingSystem.set_confirm,
    "confirm": BookingSystem.confirm,
    "cancel": BookingSystem.cancel,
    "cancel_series": BookingSystem.cancel_series,
    "waiting": BookingSystem.waiting,
    "cancel_waiting": BookingSystem.cancel_waiting,
    "bookings": BookingSystem.bookings,
    "free": BookingSystem.free,
    "plan": BookingSystem.plan,
    "find": BookingSystem.find,
    "usage": BookingSystem.usage,
    "block": BookingSystem.block,
    "unblock": BookingSystem.unblock,
    "messages": BookingSystem.messages,
}


def answer(system, command):
    name = command.get("do")
    try:
        if not isinstance(name, str) or name not in COMMANDS:
            raise Refused("unknown_command")
        fields = COMMANDS[name](system, command)
    except Refused as refusal:
        return {"ok": False, "error": str(refusal)}
    # Here, so that it follows every accepted command, whichever it is.
    system.book_waiting()
    return {"ok": True, **fields}


def main():
    system = BookingSystem()
    for line in sys.stdin:
        reply = answer(system, json.loads(line))
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
