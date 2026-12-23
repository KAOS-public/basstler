"""Booking and cancelling the same time several times."""

from dataclasses import replace

from booker import changes, fields
from booker.commands.bookings import requested, with_minutes
from booker.errors import require
from booker.times import DAY


def _repeated(candidate, every, times):
    for index in range(times):
        shift = index * every * DAY
        start, end = candidate.start + shift, candidate.end + shift
        yield replace(candidate, start=start, end=end)


def book_series(state, command):
    every = fields.whole(command["every"], least=1)
    times = fields.whole(command["times"], least=1)
    candidates = _repeated(requested(state, command), every, times)
    made = changes.create_all(state, candidates)
    number = len(state.series) + 1
    state.series[number] = [booking.number for booking in made]
    answer = {"series": number, "bookings": list(state.series[number])}
    return with_minutes(state, made, answer)


def _still_cancellable(state, number):
    numbers = state.series.get(number, []) if isinstance(number, int) else []
    existing = (state.bookings[n] for n in numbers if n in state.bookings)
    return [b for b in existing if not state.has_started(b)]


def cancel_series(state, command):
    bookings = _still_cancellable(state, command["series"])
    require(bookings, "unknown_series")
    changes.cancel(state, bookings)
    return {"cancelled": len(bookings)}
