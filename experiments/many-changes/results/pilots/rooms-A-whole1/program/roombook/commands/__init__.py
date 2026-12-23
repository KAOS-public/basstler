"""All commands by the name they have in `do`.

A command takes the state and the command object and returns the fields of its
answer, if any. It raises Refused before it changes anything.
"""
from roombook.commands import (
    blocks, bookings, clock, people, reports, rooms, series, waiting,
)

COMMANDS = {
    "add_room": rooms.add_room,
    "join": rooms.join,
    "remove_room": rooms.remove_room,
    "rooms": rooms.rooms,
    "set_gap": rooms.set_gap,
    "set_hours": rooms.set_hours,
    "book": bookings.book,
    "cancel": bookings.cancel,
    "move": bookings.move,
    "swap": bookings.swap,
    "confirm": bookings.confirm,
    "bookings": bookings.bookings,
    "book_series": series.book_series,
    "cancel_series": series.cancel_series,
    "waiting": waiting.waiting,
    "cancel_waiting": waiting.cancel_waiting,
    "block": blocks.block,
    "unblock": blocks.unblock,
    "set_quota": people.set_quota,
    "rename_person": people.rename_person,
    "messages": people.messages,
    "now": clock.now,
    "set_confirm": clock.set_confirm,
    "free": reports.free,
    "find": reports.find,
    "usage": reports.usage,
    "plan": reports.plan,
}
