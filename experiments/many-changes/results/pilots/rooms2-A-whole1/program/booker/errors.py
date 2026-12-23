"""Refusals and the order that decides between several of them."""

ERROR_ORDER = (
    "unknown_command",
    "bad_value",
    "unknown_room",
    "unknown_booking",
    "unknown_series",
    "unknown_waiting",
    "unknown_block",
    "exists",
    "past",
    "too_small",
    "outside_hours",
    "blocked",
    "over_quota",
    "taken",
    "nothing_free",
)


class Refused(Exception):
    """A command is refused; nothing may have been changed before raising."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code
