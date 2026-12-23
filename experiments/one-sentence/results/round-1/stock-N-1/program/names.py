"""The rule for everything that gets a name, such as items and places."""

import re

# Listing both cases keeps out other characters whose small form is a-z.
NAME = re.compile(r"[A-Za-z][A-Za-z0-9-]{0,19}")


def to_name(value):
    """Return the name that the value stands for, or None if it is none."""
    if not isinstance(value, str):
        return None
    trimmed = value.strip(" ")
    if not NAME.fullmatch(trimmed):
        return None
    return trimmed.lower()
