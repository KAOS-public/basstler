"""Refusing a command."""

# When several errors apply to one command, the one listed first is answered.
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
    def __init__(self, code):
        super().__init__(code)
        self.code = code
