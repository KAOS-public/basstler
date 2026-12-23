"""Commands about series of bookings."""
from dataclasses import replace

from roombook import values
from roombook.errors import refuse_if, refuse_if_any
from roombook.model import Booking
from roombook.rules import broken_rules
from roombook.timeline import DAY


def book_series(state, command):
    start, end = values.span(command)
    people = values.people(command)
    every = values.whole(command["every"], at_least=1)
    times = values.whole(command["times"], at_least=1)
    room = state.room(command["room"])

    proposals = []
    existing = list(state.bookings.values())
    for index in range(times):
        shift = index * every * DAY
        proposed = Booking(room.name, start + shift, end + shift,
                           command["person"], people)
        refuse_if_any(broken_rules(state, proposed, existing + proposals))
        proposals.append(proposed)

    series = next(state.series_numbers)
    numbers = [
        state.add_booking(replace(proposed, series=series)).number
        for proposed in proposals
    ]
    return {"series": series, "bookings": numbers}


def cancel_series(state, command):
    # Single bookings have the series None, which must not count as a series.
    remaining = [
        booking for booking in state.bookings.values()
        if booking.series is not None
        and booking.series == command["series"]
        and not state.has_started(booking)
    ]
    refuse_if(not remaining, "unknown_series")
    state.cancel_bookings(remaining)
    return {"cancelled": len(remaining)}
