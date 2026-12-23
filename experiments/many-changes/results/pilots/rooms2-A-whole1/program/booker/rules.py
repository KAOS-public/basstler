"""When is a booking possible? Every rule lives here."""

from booker.errors import ERROR_ORDER, Refused
from booker.times import DAY, day_of, week_of


def refuse_past(state, *starts):
    """Refuse when something starts before the present time."""
    if any(start < state.now for start in starts):
        raise Refused("past")


def check_places(state, places, ignoring=()):
    """Check bookings that would all get their place and time together.

    `ignoring` holds the numbers of bookings whose old place is no obstacle.
    """
    kept = [b for b in state.bookings.values() if b.number not in ignoring]
    found = []
    for index, place in enumerate(places):
        others = kept + places[:index] + places[index + 1 :]
        found.append(broken_rule(state, place, others))
    broken = [code for code in found if code]
    if broken:
        raise Refused(min(broken, key=ERROR_ORDER.index))


def check_in_turn(state, places):
    """Check bookings made one after the other, each given those before.

    Stops at the first refused one, so `places` may be a very long generator.
    Returns the places as a list.
    """
    made = list(state.bookings.values())
    existing = len(made)
    for place in places:
        code = broken_rule(state, place, made)
        if code:
            raise Refused(code)
        made.append(place)
    return made[existing:]


def broken_rule(state, place, others):
    """The code of the first rule that `place` breaks among `others`, or None."""
    rules = (
        ("past", _starts_in_past),
        ("too_small", _too_many_people),
        ("outside_hours", _outside_hours),
        ("blocked", _hits_block),
        ("over_quota", _over_quota),
        ("taken", _hits_booking),
    )
    return next((code for code, breaks in rules if breaks(state, place, others)), None)


def _starts_in_past(state, place, _others):
    return place.start < state.now


def _too_many_people(state, place, _others):
    return place.people > state.rooms[place.room].seats


def _outside_hours(state, place, _others):
    first, last = opening(state, day_of(place.start))
    return place.start < first or place.end > last


def _hits_block(state, place, _others):
    return _overlaps(place, busy(state, place.room, state.blocks.values()))


def _hits_booking(state, place, others):
    return _overlaps(place, busy(state, place.room, others))


def _over_quota(state, place, others):
    quota = state.quotas.get(place.person)
    if quota is None:
        return False
    week = week_of(place.start)
    booked = sum(
        other.minutes
        for other in others
        if other.person == place.person and week_of(other.start) == week
    )
    return booked + place.minutes > quota


def _overlaps(place, stretches):
    return any(place.start < end and start < place.end for start, end in stretches)


def opening(state, day):
    """The first and last minute of the opening hours on a day."""
    return day * DAY + state.open, day * DAY + state.close


def busy(state, room, items):
    """The stretches that bookings or blocks close for `room`, gaps included."""
    for item in items:
        if state.in_the_way(room, item.room):
            gap = state.gap_between(room, item.room)
            yield item.start - gap, item.end + gap


def free_stretches(state, room, day):
    """The longest stretches of a day in which the room can be booked."""
    first, last = opening(state, day)
    cursor = max(first, state.now)
    obstacles = [*state.bookings.values(), *state.blocks.values()]
    free = []
    for start, end in sorted(busy(state, room, obstacles)):
        if cursor < min(start, last):
            free.append((cursor, min(start, last)))
        cursor = max(cursor, end)
    if cursor < last:
        free.append((cursor, last))
    return free
