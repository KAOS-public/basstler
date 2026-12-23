"""Takes a command, runs it and answers it."""

from booker import changes, fields
from booker.commands import blocks, bookings, persons, reports, rooms, series
from booker.commands import settings, waiting
from booker.errors import Refused
from booker.model import State

# A command is a function (state, command) -> fields of the answer besides "ok".
# It must raise Refused before it changes anything.
COMMANDS = {
    function.__name__: function
    for function in (
        rooms.add_room,
        rooms.join,
        rooms.remove_room,
        rooms.set_gap,
        rooms.rooms,
        bookings.book,
        bookings.cancel,
        bookings.move,
        bookings.swap,
        bookings.confirm,
        bookings.bookings,
        series.book_series,
        series.cancel_series,
        waiting.waiting,
        waiting.cancel_waiting,
        blocks.block,
        blocks.unblock,
        blocks.blocks,
        persons.messages,
        persons.set_quota,
        persons.rename_person,
        settings.set_hours,
        settings.set_confirm,
        settings.now,
        reports.free,
        reports.find,
        reports.plan,
        reports.usage,
    )
}

# Commands that only read and answer with a list: they accept `first`.
# The value is the field of the answer that holds the list.
LISTS = {
    "rooms": "rooms",
    "bookings": "bookings",
    "waiting": "waiting",
    "blocks": "blocks",
    "messages": "messages",
    "free": "free",
    "plan": "bookings",
    "usage": "rooms",
}


class Desk:
    def __init__(self):
        self.state = State()

    def answer(self, command):
        try:
            result = self._run(command)
        except Refused as refusal:
            return {"ok": False, "error": refusal.code}
        changes.retry_waiting(self.state)
        return {"ok": True, **result}

    def _run(self, command):
        name = command.get("do")
        if not isinstance(name, str) or name not in COMMANDS:
            raise Refused("unknown_command")
        if name in LISTS and "first" in command:
            return self._run_shortened(name, command)
        return COMMANDS[name](self.state, command)

    def _run_shortened(self, name, command):
        first = fields.whole(command["first"], least=1)
        result = COMMANDS[name](self.state, command)
        key = LISTS[name]
        return {**result, key: result[key][:first]}
