"""Refusals.

When several apply to one command, the answer is the one listed first here,
so every command has to check them in this order (see REQUIREMENTS.md).
"""

UNKNOWN_COMMAND = "unknown_command"
BAD_VALUE = "bad_value"
UNKNOWN_ROOM = "unknown_room"
UNKNOWN_BOOKING = "unknown_booking"
UNKNOWN_SERIES = "unknown_series"
UNKNOWN_WAITING = "unknown_waiting"
UNKNOWN_BLOCK = "unknown_block"
EXISTS = "exists"
PAST = "past"
TOO_SMALL = "too_small"
OUTSIDE_HOURS = "outside_hours"
BLOCKED = "blocked"
OVER_QUOTA = "over_quota"
TAKEN = "taken"
NOTHING_FREE = "nothing_free"


class Refused(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code
