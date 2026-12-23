"""Commands about series of bookings."""

from dataclasses import replace

from booker import changes, fields, rules
from booker.commands.bookings import wanted
from booker.errors import Refused
from booker.model import numbered
from booker.times import DAY


def book_series(state, command):
    every = fields.whole(command["every"], 1)
    times = fields.whole(command["times"], 1)
    first = wanted(state, command)
    places = rules.check_in_turn(state, _repeated(first, every * DAY, times))
    numbers = [changes.create(state, place) for place in places]
    series = next(state.series_numbers)
    state.series[series] = numbers
    return {
        "series": series,
        "bookings": numbers[::-1],
        **changes.minutes_answer(state, [first]),
    }


def _repeated(first, step, times):
    """The places of a series in the order of time."""
    for shift in range(0, times * step, step):
        yield replace(first, start=first.start + shift, end=first.end + shift)


def cancel_series(state, command):
    numbers = numbered(state.series, command["series"], "unknown_series")
    left = [state.bookings[n] for n in numbers if n in state.bookings]
    open_ones = changes.not_started(state, left)
    if not open_ones:
        raise Refused("unknown_series")
    changes.end(state, open_ones)
    return {"cancelled": len(open_ones)}


COMMANDS = {
    "book_series": (book_series, None),
    "cancel_series": (cancel_series, None),
}
