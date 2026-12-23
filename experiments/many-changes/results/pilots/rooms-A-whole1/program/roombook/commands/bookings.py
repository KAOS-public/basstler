"""Commands about single bookings."""
from dataclasses import replace

from roombook import values
from roombook.commands.waiting import add_waiting
from roombook.errors import refuse_if, refuse_if_any
from roombook.model import Booking
from roombook.rules import broken_rules


def book(state, command):
    start, end = values.span(command)
    people = values.people(command)
    room = state.room(command["room"])
    proposed = Booking(room.name, start, end, command["person"], people)
    broken = broken_rules(state, proposed, state.bookings.values())
    if command.get("wait") is True and broken == {"taken"}:
        return {"waiting": add_waiting(state, proposed)}
    refuse_if_any(broken)
    return {"booking": state.add_booking(proposed).number}


def cancel(state, command):
    booking = state.booking(command["booking"])
    refuse_if(state.has_started(booking), "past")
    state.cancel_bookings([booking])


def move(state, command):
    start, end = values.span(command)
    room = state.room(command["room"])
    booking = state.booking(command["booking"])
    _relocate(state, [booking], [
        replace(booking, room=room.name, start=start, end=end)
    ])


def swap(state, command):
    values.require(command["first"] != command["second"])
    first = state.booking(command["first"])
    second = state.booking(command["second"])
    _relocate(state, [first, second], [
        replace(first, room=second.room, start=second.start, end=second.end),
        replace(second, room=first.room, start=first.start, end=first.end),
    ])


def confirm(state, command):
    booking = state.booking(command["booking"])
    refuse_if(state.has_started(booking), "past")
    state.bookings[booking.number] = replace(booking, confirmed=True)


def bookings(state, command):
    room = state.room(command["room"])
    listed = sorted(
        (b for b in state.bookings.values() if b.room == room.name),
        key=lambda booking: booking.start,
    )
    return {"bookings": [
        {"booking": b.number, "start": b.start, "end": b.end,
         "person": b.person, "people": b.people}
        for b in listed
    ]}


def _relocate(state, old, new):
    """Move all of the `old` bookings to their `new` places, or none of them."""
    leaving = {booking.number for booking in old}
    staying = [b for b in state.bookings.values() if b.number not in leaving]
    broken = {"past"} if any(map(state.has_started, old)) else set()
    for proposed in new:
        partners = [other for other in new if other is not proposed]
        broken |= broken_rules(state, proposed, staying + partners)
    refuse_if_any(broken)
    state.move_bookings(new)
