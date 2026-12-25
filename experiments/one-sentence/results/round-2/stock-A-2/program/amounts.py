"""What counts as an amount, saying how many or how much."""
from fields import BadField

LOWEST = 1
HIGHEST = 1_000_000
HIGHEST_PERCENT = 100


class BadCount(BadField):
    """The value under a field of a request is not an amount."""

    error = "bad-count"


def read_count(request, field):
    """Return the whole number from LOWEST to HIGHEST under the field.

    Raise BadCount if there is none there.
    """
    return read_whole_number(request, field, LOWEST)


def read_minimum_count(request, field):
    """Return the whole number from 0 to HIGHEST under the field.

    Raise BadCount if there is none there.
    """
    return read_whole_number(request, field, 0)


def read_percent(request, field):
    """Return the whole number from 0 to HIGHEST_PERCENT under the field.

    Raise BadCount if there is none there.
    """
    return read_whole_number(request, field, 0, HIGHEST_PERCENT)


def read_whole_number(request, field, lowest, highest=HIGHEST):
    """Return the whole number from `lowest` to `highest` under the field.

    Raise BadCount if there is none there.
    """
    value = request.get(field)
    # Not isinstance(), which would let true pass as the number 1.
    if type(value) is int and lowest <= value <= highest:
        return value
    raise BadCount(field)
