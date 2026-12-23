"""When a booking is possible. Every command that places bookings asks here."""
from roombook.timeline import DAY, day_of, overlap, subtract, week_of


def broken_rules(state, proposed, others):
    """The error codes of all rules that `proposed` breaks next to the bookings `others`."""
    checks = {
        "past": proposed.start < state.now,
        "too_small": proposed.people > state.rooms[proposed.room].seats,
        "outside_hours": not _within_hours(state, proposed),
        "blocked": any(
            overlap(proposed.start, proposed.end, start, end)
            for start, end in _blocked_stretches(state, proposed.room)
        ),
        "over_quota": _over_quota(state, proposed, others),
        "taken": any(
            overlap(proposed.start, proposed.end, start, end)
            for start, end in _taken_stretches(state, proposed.room, others)
        ),
    }
    return {code for code, broken in checks.items() if broken}


def free_stretches(state, room, day):
    """The longest stretches of the day in which any booking of the room would be
    accepted, leaving aside the rules about people."""
    open_, close = state.hours
    midnight = day * DAY
    window = (max(midnight + open_, state.now), midnight + close)
    busy = [
        *_blocked_stretches(state, room),
        *_taken_stretches(state, room, state.bookings.values()),
    ]
    return subtract(window, busy)


def _within_hours(state, proposed):
    open_, close = state.hours
    midnight = day_of(proposed.start) * DAY
    return midnight + open_ <= proposed.start and proposed.end <= midnight + close


def _blocked_stretches(state, room):
    """The stretches that no booking of the room may overlap because of blocks."""
    return [
        (block.start, block.end)
        for block in state.blocks.values()
        if state.in_the_way(room, block.room)
    ]


def _taken_stretches(state, room, bookings):
    """The stretches that no booking of the room may overlap because of `bookings`,
    each widened by the gap that has to be kept."""
    for booking in bookings:
        if state.in_the_way(room, booking.room):
            gap = max(state.rooms[room].gap, state.rooms[booking.room].gap)
            yield booking.start - gap, booking.end + gap


def _over_quota(state, proposed, others):
    quota = state.quotas.get(proposed.person)
    if quota is None:
        return False
    booked = sum(
        other.minutes
        for other in others
        if other.person == proposed.person
        and week_of(other.start) == week_of(proposed.start)
    )
    return booked + proposed.minutes > quota
