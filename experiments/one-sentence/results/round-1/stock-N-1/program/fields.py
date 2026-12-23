"""The fields of a call, and of the entries of its lists, and their checks."""

from functools import partial
from typing import Callable, NamedTuple

from amounts import LEAST, MOST, to_amount
from names import to_name
from replies import error


class Field(NamedTuple):
    key: str
    # Takes the value under the key and returns (what it stands for, None),
    # or (None, the error answer) if it is wrong.
    read: Callable


def read_fields(fields, source):
    """Read the fields from the dict, in order, up to the first wrong one.

    Returns (values by key, None), or (None, the error answer).
    """
    values = {}
    for field in fields:
        values[field.key], problem = field.read(source.get(field.key))
        if problem:
            return None, problem
    return values, None


def name_field(key):
    return _single_field(key, to_name, "bad-name")


def amount_field(key, least=LEAST, most=MOST):
    convert = partial(to_amount, least=least, most=most)
    return _single_field(key, convert, "bad-count")


def list_field(key, *entry_fields):
    """A list of at least one entry, each an object with the entry fields."""
    return Field(key, partial(_read_list, key, entry_fields))


def _single_field(key, convert, error_code):
    """A field whose converter returns None for a wrong value."""
    def read(value):
        result = convert(value)
        if result is None:
            return None, error(error_code, field=key)
        return result, None

    return Field(key, read)


def _read_list(key, entry_fields, value):
    if not isinstance(value, list) or not value:
        return None, error("bad-list", field=key)
    entries = []
    for line, entry in enumerate(value, start=1):
        source = entry if isinstance(entry, dict) else {}
        values, problem = read_fields(entry_fields, source)
        if problem:
            return None, {**problem, "line": line}
        entries.append(values)
    return entries, None
