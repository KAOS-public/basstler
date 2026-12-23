"""The only places where bookings are created, moved or ended.

Each sends the message to the person, so always go through these functions.
"""

from booker import rules
from booker.errors import Refused


def send(state, kind, booking):
    state.messages.append(
        {
            "person": booking.person,
            "kind": kind,
            "booking": booking.number,
            "room": booking.room,
            "start": booking.start,
            "end": booking.end,
        }
    )


def create(state, place):
    place.number = next(state.booking_numbers)
    state.bookings[place.number] = place
    send(state, "booked", place)
    return place.number


def move(state, moves):
    """Give bookings new places: `moves` is a list of (booking, new place)."""
    for booking, place in sorted(moves, key=lambda pair: pair[0].number):
        if booking.place != place.place:
            booking.confirmed = False
        booking.room, booking.start, booking.end = place.place
        send(state, "moved", booking)


def end(state, bookings, silent_if_started=False):
    for booking in sorted(bookings, key=lambda b: b.number):
        del state.bookings[booking.number]
        if not (silent_if_started and booking.start < state.now):
            send(state, "cancelled", booking)


def not_started(state, bookings):
    """The bookings that can still be cancelled."""
    return [b for b in bookings if b.start >= state.now]


def retry_waiting(state):
    """Turn every waiting request that is now possible into a booking."""
    for number, request in sorted(state.waiting.items()):
        try:
            rules.check_places(state, [request])
        except Refused:
            continue
        del state.waiting[number]
        create(state, request)


def minutes_answer(state, bookings):
    """What the persons of these bookings have booked altogether."""
    persons = {booking.person for booking in bookings}
    booked = (b.minutes for b in state.bookings.values() if b.person in persons)
    return {"minutes": sum(booked)}
