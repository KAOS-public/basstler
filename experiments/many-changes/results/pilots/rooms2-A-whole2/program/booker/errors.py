"""Error codes and the order that decides which one a command answers with."""

ORDER = (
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
    """A command is refused; whoever raises it must have changed nothing."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def require(condition, code):
    if not condition:
        raise Refused(code)


def first_of(codes):
    return min(codes, key=ORDER.index)
