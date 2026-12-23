"""The way a command is refused."""


class Refused(Exception):
    """Carries the error code of a refused command.

    Commands check in this order, so that the first error that applies wins:
    unknown_command, bad_value, unknown_room, unknown_booking, unknown_series,
    unknown_waiting, unknown_block, exists, past, too_small, outside_hours,
    blocked, over_quota, taken, nothing_free.
    """

    def __init__(self, code):
        super().__init__(code)
        self.code = code
