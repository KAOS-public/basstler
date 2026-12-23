"""The fields of a call and how they are checked.

A kind of field is a function: given the key of a field and the value found
there, it returns (value to use, None), or (None, the error to answer).
"""

from functools import partial

from amounts import to_amount
from names import normalize


def read_fields(source, fields):
    """Return (values, None), or (None, the error of the first wrong field).

    The fields map each key to its kind, in the order in which they are checked.
    """
    values = {}
    for key, kind in fields.items():
        values[key], error = kind(key, source.get(key))
        if error:
            return None, error
    return values, None


def _single(read, error):
    """A kind of field with one value; read returns None if it is wrong."""

    def kind(key, value):
        result = read(value)
        if result is None:
            return None, {"error": error, "field": key}
        return result, None

    return kind


def AS_GIVEN(key, value):
    """A kind of field that the command checks itself."""
    return value, None


NAME = _single(normalize, "bad-name")
AMOUNT = _single(to_amount, "bad-count")
AMOUNT_OR_ZERO = _single(partial(to_amount, lowest=0), "bad-count")
PERCENT = _single(partial(to_amount, lowest=0, highest=100), "bad-count")


def at_line(error, line):
    """Say which entry of a list, counted from 1, caused the error."""
    return {**error, "line": line}


def list_of(entry_fields):
    """A kind of field: a list, not empty, of entries with these fields."""

    def kind(key, value):
        if not isinstance(value, list) or not value:
            return None, {"error": "bad-list", "field": key}
        entries = []
        for line, entry in enumerate(value, start=1):
            # What is not an object counts as one without fields.
            source = entry if isinstance(entry, dict) else {}
            values, error = read_fields(source, entry_fields)
            if error:
                return None, at_line(error, line)
            entries.append(values)
        return entries, None

    return kind
