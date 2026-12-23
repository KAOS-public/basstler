"""Names of items, places and whatever else gets one."""

import re

# Spelled out: \w, \d and re.IGNORECASE would let characters beyond ASCII in.
VALID_NAME = re.compile(r"[A-Za-z][A-Za-z0-9-]{0,19}")


def normalize(value):
    """Return the name that the value stands for, or None if it is not one."""
    if not isinstance(value, str):
        return None
    trimmed = value.strip(" ")
    # Matched before lowering: lower() turns the Kelvin sign into an ASCII k.
    if not VALID_NAME.fullmatch(trimmed):
        return None
    return trimmed.lower()
