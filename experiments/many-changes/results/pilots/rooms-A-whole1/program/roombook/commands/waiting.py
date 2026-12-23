"""Waiting requests: bookings that wait until their time is no longer taken."""
from roombook.model import Waiting
from roombook.rules import broken_rules


def add_waiting(state, wish):
    """Keep the proposed booking `wish` as a waiting request and return its number."""
    number = next(state.waiting_numbers)
    state.waiting[number] = Waiting(
        wish.room, wish.start, wish.end, wish.person, wish.people, number
    )
    return number


def admit_waiting(state):
    """Try every waiting request once, in the order of their numbers."""
    for request in list(state.waiting.values()):
        proposed = request.as_booking()
        if not broken_rules(state, proposed, state.bookings.values()):
            del state.waiting[request.number]
            state.add_booking(proposed)


def waiting(state, command):
    room = state.room(command["room"])
    return {"waiting": [
        {"waiting": w.number, "start": w.start, "end": w.end,
         "person": w.person, "people": w.people}
        for w in state.waiting.values() if w.room == room.name
    ]}


def cancel_waiting(state, command):
    del state.waiting[state.waiting_request(command["waiting"]).number]
