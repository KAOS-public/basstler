"""Lists in a call: each entry is an object with fields of its own."""
from functools import partial

from fields import BadField, read_fields
from refusal import Refusal


class BadList(BadField):
    """The value under a field of a request is not a list with entries."""

    error = "bad-list"


def each_line(entries, handle):
    """Return what `handle` returns for each entry, taken in order.

    A Refusal raised for an entry also gets `line`, its position counted from 1.
    """
    results = []
    for line, entry in enumerate(entries, start=1):
        try:
            results.append(handle(entry))
        except Refusal as refusal:
            refusal.details["line"] = line
            raise
    return results


def read_entry(readers, entry):
    """Read an entry's fields. One that is not an object has no fields."""
    return read_fields(entry if isinstance(entry, dict) else {}, readers)


def list_of(readers):
    """Return the reader of a list whose entries have the readers' fields."""
    def read_list(request, field):
        value = request.get(field)
        if not isinstance(value, list) or not value:
            raise BadList(field)
        return each_line(value, partial(read_entry, readers))

    return read_list


def join_lines(lines):
    """Return {item: count}, the counts of each item summed.

    The items stay in the order in which each of them first appears.
    """
    counts = {}
    for line in lines:
        counts[line["item"]] = counts.get(line["item"], 0) + line["count"]
    return counts
