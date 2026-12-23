"""How a command is refused.

When several errors apply, the first of ORDER is answered. The code keeps this by checking in that
order, and with `first_of` where it checks several things that can each be refused.
"""

ORDER = ("unknown_command", "bad_value", "unknown_room", "unknown_booking", "unknown_series", "unknown_waiting",
         "unknown_block", "exists", "past",
         "too_small", "outside_hours", "blocked", "over_quota", "taken",
         "nothing_free")


class Refused(Exception):
    """A refused command; the argument is the error code."""


def first_of(refusals):
    """The one of the refusals whose error comes first in ORDER."""
    return min(refusals, key=lambda refused: ORDER.index(str(refused)))
