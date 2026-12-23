"""The only places that create, move or end bookings, so messages are never missed.

Whenever several bookings are affected, messages go out in booking number order.
"""

from dataclasses import replace

from booker import rules
from booker.errors import Refused, first_of
from booker.model import Message


def _send(state, kind, booking):
    message = Message(booking.person, kind, booking.number, *booking.place)
    state.messages.append(message)


def _store(state, candidate):
    booking = replace(candidate, number=state.next_booking)
    state.bookings[booking.number] = booking
    state.next_booking += 1
    return booking


def create_all(state, candidates):
    """Books all candidates, one after the other, or none of them."""
    first_number = state.next_booking
    made = []
    try:
        for candidate in candidates:
            rules.check(state, candidate)
            made.append(_store(state, candidate))
    except Refused:
        for booking in made:
            del state.bookings[booking.number]
        state.next_booking = first_number
        raise
    for booking in made:
        _send(state, "booked", booking)
    return made


def create(state, candidate):
    return create_all(state, [candidate])[0]


def cancel(state, bookings):
    for booking in sorted(bookings, key=lambda b: b.number):
        del state.bookings[booking.number]
        _send(state, "cancelled", booking)


def relocate(state, places):
    """Gives bookings new places {number: (room, start, end)}, all or none."""
    bookings = [state.bookings[number] for number in sorted(places)]
    old_places = [booking.place for booking in bookings]
    for booking in bookings:
        booking.place = places[booking.number]
    problems = [code for b in bookings if (code := rules.problem(state, b))]
    if problems:
        for booking, old_place in zip(bookings, old_places):
            booking.place = old_place
        raise Refused(first_of(problems))
    for booking, old_place in zip(bookings, old_places):
        booking.confirmed = booking.confirmed and booking.place == old_place
        _send(state, "moved", booking)


def retry_waiting(state):
    """Tries every waiting request once, in the order of their numbers."""
    for number, request in sorted(state.waiting.items()):
        try:
            create(state, replace(request, number=0))
        except Refused:
            continue
        del state.waiting[number]
