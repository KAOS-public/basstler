# The errors about putting a booking to a time, the one that takes precedence
# first.
PLACEMENT_ERRORS = ("too_small", "outside_hours", "blocked", "over_quota",
                    "taken")


def first_of(refusals):
    """The one of several placement refusals that takes precedence."""
    return min(refusals, key=lambda r: PLACEMENT_ERRORS.index(r.code))


class Refused(Exception):
    """A command that is not accepted; `code` is the error it answers with."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code
