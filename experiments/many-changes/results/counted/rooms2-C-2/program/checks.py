"""The checks that commands share. Each refuses with its error code.

A command calls them in the order of their errors: bad_value, unknown_room,
unknown_booking, unknown_series, unknown_waiting,
unknown_block, exists, past, too_small, outside_hours, blocked, over_quota, taken,
nothing_free.
"""

from itertools import groupby

from store import DAY, WEEK

LONGEST_ROOM_NAME = 12

# The order named above: of several errors that apply, a command answers with the one that comes first here.
ERROR_ORDER = ("bad_value", "unknown_room", "unknown_booking", "unknown_series", "unknown_waiting",
               "unknown_block", "exists", "past", "too_small", "outside_hours", "blocked", "over_quota", "taken",
               "nothing_free")


class Refused(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def refuse_if(condition, code):
    if condition:
        raise Refused(code)


def is_whole_number(value, least):
    return isinstance(value, int) and value >= least


def check_count(value):
    """For numbers of things, such as seats, people or minutes of a length: a whole number of at least 1."""
    refuse_if(not is_whole_number(value, 1), "bad_value")


def new_room_name(given):
    """The name under which a new room is kept; every command that makes a room uses this."""
    name = given.strip()
    refuse_if(not 1 <= len(name) <= LONGEST_ROOM_NAME, "bad_value")
    return name


def joined_parts(store, given):
    """The names of the parts of a new joined room: at least two different rooms, none of them joined itself."""
    refuse_if(not isinstance(given, list), "bad_value")
    parts = frozenset(given)
    refuse_if(len(parts) < 2, "bad_value")
    refuse_if(any(part in store.rooms and store.rooms[part].parts for part in parts), "bad_value")
    for part in parts:
        check_room(store, part)
    return parts


def check_gap(minutes):
    refuse_if(not is_whole_number(minutes, 0), "bad_value")


def check_optional_minutes(minutes, least):
    """For settings that can be off: a whole number of at least `least`, or None."""
    refuse_if(minutes is not None and not is_whole_number(minutes, least), "bad_value")


def check_times(start, end):
    refuse_if(not is_whole_number(start, 0), "bad_value")
    refuse_if(not is_whole_number(end, start + 1), "bad_value")


def check_hours(opening, closing):
    """For opening hours, in minutes from the beginning of a day."""
    check_times(opening, closing)
    refuse_if(closing > DAY, "bad_value")


def check_day_or_week(number):
    refuse_if(not is_whole_number(number, 0), "bad_value")


def check_room(store, room):
    refuse_if(room not in store.rooms, "unknown_room")


def check_booking(store, number):
    refuse_if(number not in store.bookings, "unknown_booking")


def bookings_left(store, series):
    """The numbers of the bookings of the series that still exist and have not started before now; a series
    without any is unknown.
    """
    existing = (number for number in store.series.get(series, []) if number in store.bookings)
    left = [number for number in existing if not store.is_past(store.bookings[number].start)]
    refuse_if(not left, "unknown_series")
    return left


def check_waiting(store, number):
    refuse_if(number not in store.waiting, "unknown_waiting")


def check_block(store, number):
    refuse_if(number not in store.blocks, "unknown_block")


def check_not_past(store, start):
    """Nothing is put to a time that starts before now, and a booking that started before now stays as it is."""
    refuse_if(store.is_past(start), "past")


def check_fits(store, room, people):
    refuse_if(people > store.rooms[room].seats, "too_small")


def check_open(store, start, end):
    """Every command that puts a booking to a time uses this: within one day and its opening hours."""
    midnight = start - start % DAY
    too_early = start < midnight + store.hours["open"]
    too_late = end > midnight + store.hours["close"]
    refuse_if(too_early or too_late, "outside_hours")


def check_unblocked(store, room, start, end):
    """A booking keeps the gap from every block of a room in its room's way, as from bookings."""
    refuse_if(any(store.is_too_close(room, b, start, end) for b in store.blocks_in_way(room)), "blocked")


def check_free(store, room, start, end, own):
    """`own` is the number of the booking being placed, whose old time is no obstacle; None for a new one."""
    others = (b for b in store.bookings_in_way(room) if b.number != own)
    refuse_if(any(store.is_too_close(room, b, start, end) for b in others), "taken")


def check_quota(store, booking):
    """The person's minutes in the week of the booking, with it at its new time, must be within their quota."""
    quota = store.quotas.get(booking.person)
    if quota is None:
        return
    others = store.minutes_in_week(booking.person, booking.start // WEEK, without=booking.number)
    refuse_if(others + booking.minutes > quota, "over_quota")


def check_place(store, booking):
    """The rules of a place and time that follow the checks of the single fields, for new and moved bookings.

    `booking` is as it shall be; what is kept under its number, its old place and time, is no obstacle.
    """
    check_not_past(store, booking.start)  # also in `check_when`, but its error comes before `too_small`
    check_fits(store, booking.room, booking.people)
    check_when(store, booking.room, booking.start, booking.end, own=booking.number,
               before_taken=lambda: check_quota(store, booking))


def check_places(store, bookings):
    """`check_place` for bookings that get new places all at once: their old places are no obstacle, their new ones
    are to each other. Of the refusals of all of them, the one first in `ERROR_ORDER` counts.
    """
    with store.tentative() as put:
        for booking in bookings:
            put(booking)
        refusals = [refusal(check_place, store, booking) for booking in bookings]
    codes = [code for code in refusals if code]
    if codes:
        raise Refused(min(codes, key=ERROR_ORDER.index))


def check_when(store, room, start, end, own=None, before_taken=lambda: None):
    """All rules about when a room can be booked; rules about people do not belong here.

    `free` asks this about single minutes, so a new rule put here counts there too. A rule that does not judge
    each minute for itself (say, on the length of a booking) also needs a change of `free_stretches`.
    `before_taken` checks the rules about people whose errors stand before `taken`.
    """
    check_not_past(store, start)
    check_open(store, start, end)
    check_unblocked(store, room, start, end)
    before_taken()
    check_free(store, room, start, end, own)


def refusal(check, *args):
    """The error code with which the check refuses, or None."""
    try:
        check(*args)
    except Refused as refused:
        return refused.code
    return None


def passes(check, *args):
    """Whether the check refuses nothing."""
    return refusal(check, *args) is None


def free_stretches(store, room, day):
    """The longest stretches of that day that can be booked, as pairs of start and end, earliest first."""
    minutes = range(day * DAY, (day + 1) * DAY)
    runs = groupby(minutes, key=lambda minute: passes(check_when, store, room, minute, minute + 1))
    stretches = (list(run) for bookable, run in runs if bookable)
    return [(stretch[0], stretch[-1] + 1) for stretch in stretches]


def earliest_start(store, room, day, minutes):
    """The first minute of that day from which the room can be booked for so many minutes, or None."""
    stretches = free_stretches(store, room, day)
    return next((start for start, end in stretches if end - start >= minutes), None)
