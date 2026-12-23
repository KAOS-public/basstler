"""Waiting requests; `book` makes them and changes.retry_waiting serves them."""

from booker.commands.bookings import entry


def waiting(state, command):
    room = state.room(command["room"]).name
    found = [w for _, w in sorted(state.waiting.items(), reverse=True)]
    return {"waiting": [entry(w, "waiting") for w in found if w.room == room]}


def cancel_waiting(state, command):
    request = state.waiting_request(command["waiting"])
    del state.waiting[request.number]
    return {}
