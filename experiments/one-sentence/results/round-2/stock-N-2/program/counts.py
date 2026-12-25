"""The one rule for every number that says how many or how much."""

from stock import Refused


def read_count(request, field, least=1, most=1_000_000):
    """Return the whole number under the field, or refuse it.

    A command whose description gives other bounds passes them as least and most.
    """
    given = request.get(field)
    # Not isinstance, as true and false are instances of int too.
    if type(given) is int and least <= given <= most:
        return given
    raise Refused("bad-count", field=field)


def joined_by_item(counts):
    """Return (item, count) once for each item of the counts, with the sum."""
    sums = {}  # keeps each item at the position where it was first added
    for item, count in counts:
        sums[item] = sums.get(item, 0) + count
    return tuple(sums.items())
