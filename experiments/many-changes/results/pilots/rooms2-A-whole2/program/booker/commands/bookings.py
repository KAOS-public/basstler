"""Booking, cancelling, moving, swapping, confirming and listing bookings."""

from dataclasses import replace

from booker import changes, fields
from booker.errors import Refused, require
from booker.model import Booking


def requested(state, command):
    """The booking a command asks for, after checking its values and room."""
    start, end = fields.time_range(command)
    people = fields.people(command)
    room = state.room(command["room"]).name
    return Booking(room, start, end, command["person"], people)


def with_minutes(state, bookings, answer):
    """Adds `minutes`, which every command that places bookings answers with."""
    persons = {booking.person for booking in bookings}
    return {**answer, "minutes": state.minutes_of(persons)}


def _wait(state, candidate):
    number = state.next_waiting
    state.waiting[number] = replace(candidate, number=number)
    state.next_waiting += 1
    return {"waiting": number}


def book(state, command):
    candidate = requested(state, command)
    try:
        booking = changes.create(state, candidate)
    except Refused as refusal:
        if refusal.code != "taken" or command.get("wait") is not True:
            raise
        return _wait(state, candidate)
    return with_minutes(state, [booking], {"booking": booking.number})


def _changeable(state, booking):
    require(not state.has_started(booking), "past")
    return booking


def cancel(state, command):
    booking = _changeable(state, state.booking(command["booking"]))
    changes.cancel(state, [booking])
    return {}


def move(state, command):
    start, end = fields.time_range(command)
    room = state.room(command["room"]).name
    booking = _changeable(state, state.booking(command["booking"]))
    changes.relocate(state, {booking.number: (room, start, end)})
    return with_minutes(state, [booking], {})


def swap(state, command):
    require(command["first"] != command["second"], "bad_value")
    first = state.booking(command["first"])
    second = state.booking(command["second"])
    _changeable(state, first)
    _changeable(state, second)
    places = {first.number: second.place, second.number: first.place}
    changes.relocate(state, places)
    return with_minutes(state, [first, second], {})


def confirm(state, command):
    _changeable(state, state.booking(command["booking"])).confirmed = True
    return {}


def entry(booking, number_name="booking"):
    """A booking or waiting request as lists show it."""
    return {
        number_name: booking.number,
        "start": booking.start,
        "end": booking.end,
        "person": booking.person,
        "people": booking.people,
    }


def bookings(state, command):
    room = state.room(command["room"]).name
    found = [b for b in state.bookings.values() if b.room == room]
    found.sort(key=lambda b: b.start)
    return {"bookings": [entry(b) for b in found]}
