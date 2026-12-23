"""Commands about single bookings."""

from dataclasses import replace

from booker import changes, fields, rules
from booker.errors import Refused
from booker.model import Booking, in_room, numbered


def wanted(state, command):
    """The place and time that `book` and `book_series` ask for."""
    start, end = fields.interval(command)
    people = fields.people(command)
    room = state.room(command["room"]).name
    return Booking(room, start, end, command["person"], people)


def book(state, command):
    place = wanted(state, command)
    try:
        rules.check_places(state, [place])
    except Refused as refusal:
        if refusal.code != "taken" or command.get("wait") is not True:
            raise
        return _wait(state, place)
    number = changes.create(state, place)
    return {"booking": number, **changes.minutes_answer(state, [place])}


def _wait(state, request):
    request.number = next(state.waiting_numbers)
    state.waiting[request.number] = request
    return {"waiting": request.number}


def _booking(state, number):
    return numbered(state.bookings, number, "unknown_booking")


def cancel(state, command):
    booking = _booking(state, command["booking"])
    rules.refuse_past(state, booking.start)
    changes.end(state, [booking])
    return {}


def confirm(state, command):
    booking = _booking(state, command["booking"])
    rules.refuse_past(state, booking.start)
    booking.confirmed = True
    return {}


def move(state, command):
    start, end = fields.interval(command)
    room = state.room(command["room"]).name
    booking = _booking(state, command["booking"])
    place = replace(booking, room=room, start=start, end=end)
    return _relocate(state, [(booking, place)])


def swap(state, command):
    fields.require(command["first"] != command["second"])
    one = _booking(state, command["first"])
    two = _booking(state, command["second"])
    return _relocate(state, [(one, _at(one, two)), (two, _at(two, one))])


def _at(booking, other):
    """`booking` as it would be in the place and time of `other`."""
    return replace(booking, room=other.room, start=other.start, end=other.end)


def _relocate(state, moves):
    """Move several bookings at once: `moves` is a list of (booking, new place)."""
    old = [booking for booking, _ in moves]
    rules.refuse_past(state, *(booking.start for booking in old))
    places = [place for _, place in moves]
    rules.check_places(state, places, ignoring={b.number for b in old})
    changes.move(state, moves)
    return changes.minutes_answer(state, old)


def bookings(state, command):
    room = state.room(command["room"]).name
    found = sorted(in_room(state.bookings.values(), room), key=lambda b: b.start)
    return {"bookings": [{"booking": b.number, **b.details()} for b in found]}


COMMANDS = {
    "book": (book, None),
    "cancel": (cancel, None),
    "confirm": (confirm, None),
    "move": (move, None),
    "swap": (swap, None),
    "bookings": (bookings, "bookings"),
}
