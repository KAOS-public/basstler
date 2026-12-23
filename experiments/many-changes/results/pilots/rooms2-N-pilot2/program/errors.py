"""Why a command is refused.

When several errors apply, the one that comes first in ORDER wins. Every command
has to check in this order.
"""

ORDER = (
    "unknown_command", "bad_value", "unknown_room", "unknown_booking",
    "unknown_series", "unknown_waiting", "unknown_block", "exists", "past",
    "too_small", "outside_hours", "blocked", "over_quota", "taken",
    "nothing_free",
)


class Refused(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def first_in_order(refusals):
    """The one of several refusals that a command has to answer with."""
    return min(refusals, key=lambda refusal: ORDER.index(refusal.code))
