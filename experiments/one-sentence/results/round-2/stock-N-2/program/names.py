"""The one rule for every name of an item, a place or anything else."""

import re

from stock import Refused

# Spelled out, as \w, \d and str.lower() also accept characters beyond ASCII.
NAME = re.compile(r"[A-Za-z][A-Za-z0-9-]{0,19}")


def read_name(request, field):
    """Return the name under the field in its stored form, or refuse it."""
    given = request.get(field)
    if isinstance(given, str):
        spelled = given.strip(" ")
        if NAME.fullmatch(spelled):
            return spelled.lower()
    raise Refused("bad-name", field=field)
