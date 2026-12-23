"""Commands about waiting requests (they are made by `book`)."""

from booker.model import in_room, newest_first, numbered


def waiting(state, command):
    room = state.room(command["room"]).name
    found = newest_first(in_room(state.waiting.values(), room))
    return {"waiting": [{"waiting": w.number, **w.details()} for w in found]}


def cancel_waiting(state, command):
    request = numbered(state.waiting, command["waiting"], "unknown_waiting")
    del state.waiting[request.number]
    return {}


COMMANDS = {
    "waiting": (waiting, "waiting"),
    "cancel_waiting": (cancel_waiting, None),
}
