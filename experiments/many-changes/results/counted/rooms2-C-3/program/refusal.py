"""How a command is refused."""


class Refused(Exception):
    """Raised with the error code of the answer. A command checks in this order:
    unknown_command, bad_value, unknown_room, unknown_booking,
    unknown_series,
    unknown_waiting, unknown_block, exists, past, too_small, outside_hours, blocked, over_quota, taken, nothing_free."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code
