"""When a booking may have its place and time.

Every command that puts a booking somewhere asks `problem`, and `free_stretches`
answers the same question for times; a new rule belongs in both.
"""

from booker.errors import Refused
from booker.times import DAY, WEEK


def overlap(one, other):
    return one.start < other.end and other.start < one.end


def _closed_time(state, room, other):
    """The time `other` keeps a booking in `room` out of, gap included."""
    gap = state.gap_between(room, other.room)
    return other.start - gap, other.end + gap


def _keeps_out(state, booking, others):
    for other in others:
        if state.in_the_way(booking.room, other.room):
            start, end = _closed_time(state, booking.room, other)
            if booking.start < end and start < booking.end:
                return True
    return False


def _opening_time(state, day):
    opens, closes = state.hours
    return day * DAY + opens, day * DAY + closes


def _starts_in_past(state, booking):
    return state.has_started(booking)


def _too_small(state, booking):
    return booking.people > state.rooms[booking.room].seats


def _outside_hours(state, booking):
    opens, closes = _opening_time(state, booking.start // DAY)
    return booking.start < opens or booking.end > closes


def _blocked(state, booking):
    return _keeps_out(state, booking, state.blocks.values())


def _over_quota(state, booking):
    quota = state.quotas.get(booking.person)
    if quota is None:
        return False
    week = booking.start // WEEK
    others = sum(
        other.minutes
        for other in state.bookings.values()
        if other.person == booking.person
        and other.number != booking.number
        and other.start // WEEK == week
    )
    return others + booking.minutes > quota


def _taken(state, booking):
    others = (b for b in state.bookings.values() if b.number != booking.number)
    return _keeps_out(state, booking, others)


RULES = (  # in the order of errors.ORDER
    ("past", _starts_in_past),
    ("too_small", _too_small),
    ("outside_hours", _outside_hours),
    ("blocked", _blocked),
    ("over_quota", _over_quota),
    ("taken", _taken),
)


def problem(state, booking):
    """The error code that forbids this booking, or None."""
    return next((code for code, broken in RULES if broken(state, booking)), None)


def check(state, booking):
    code = problem(state, booking)
    if code:
        raise Refused(code)


def free_stretches(state, room, day):
    """The longest stretches (start, end) of a day that can be booked in a room."""
    start, end = _opening_time(state, day)
    start = max(start, state.now)
    others = [*state.bookings.values(), *state.blocks.values()]
    closed = sorted(
        _closed_time(state, room, other)
        for other in others
        if state.in_the_way(room, other.room)
    )
    stretches = []
    for closed_start, closed_end in closed:
        if start < min(closed_start, end):
            stretches.append((start, min(closed_start, end)))
        start = max(start, closed_end)
    if start < end:
        stretches.append((start, end))
    return stretches
