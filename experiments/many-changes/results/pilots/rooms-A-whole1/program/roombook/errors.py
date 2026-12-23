"""Error codes and which of them wins when several apply."""

# Earlier codes win over later ones.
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
    """A command is refused; nothing may have been changed when this is raised."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def refuse_if(condition, code):
    if condition:
        raise Refused(code)


def refuse_if_any(codes):
    """Refuse with the first of the codes in ORDER, if there is any."""
    if codes:
        raise Refused(min(codes, key=ORDER.index))
