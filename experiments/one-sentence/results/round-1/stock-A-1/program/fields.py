"""The rules for the fields of a request: names, amounts and lists."""

import re

from refusal import Refused, each_line

# Both cases are spelled out: ignoring case would also let in non-ASCII letters.
NAME = re.compile(r"[A-Za-z][A-Za-z0-9-]{0,19}")
MIN_COUNT = 1
MAX_COUNT = 1_000_000
MAX_PERCENT = 100


def read_name(request, field):
    """Return the name under the field, in the form it is stored and shown.

    Raises Refused if the field is missing or holds no valid name.
    """
    value = request.get(field)
    if isinstance(value, str):
        text = value.strip(" ")
        if NAME.fullmatch(text):
            return text.lower()
    raise Refused("bad-name", field=field)


def count_from(lowest, highest=MAX_COUNT):
    """Return the reader of an amount from lowest up to highest.

    It returns the amount under the field and raises Refused if the field is
    missing or holds no whole number within the bounds.
    """
    def read(request, field):
        value = request.get(field)
        # Not isinstance: true and false would pass as integers.
        if type(value) is int and lowest <= value <= highest:
            return value
        raise Refused("bad-count", field=field)

    return read


# How many or how much of something.
read_count = count_from(MIN_COUNT)
# An amount that may also be none at all.
read_count_or_none = count_from(0)
# A share of a whole, in hundredths.
read_percent = count_from(0, MAX_PERCENT)


def with_fields(request, readers):
    """Return the request with the values of the fields as their readers give.

    The readers map each field to the function that reads it. Raises Refused
    for the first wrong field, in the order of the readers.
    """
    return {**request,
            **{field: read(request, field) for field, read in readers.items()}}


def list_of(readers):
    """Return the reader of a list whose entries have the fields of the readers.

    It raises Refused if the field is missing or holds no list or an empty one,
    and for the first wrong field of the first wrong entry. An entry that is
    not an object counts as one without fields.
    """
    def read_entry(entry):
        return with_fields(entry if isinstance(entry, dict) else {}, readers)

    def read_list(request, field):
        value = request.get(field)
        if not isinstance(value, list) or not value:
            raise Refused("bad-list", field=field)
        return each_line(value, read_entry)

    return read_list
