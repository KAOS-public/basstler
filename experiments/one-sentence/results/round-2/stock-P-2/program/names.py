"""Names of items, places and whatever else gets a name."""

import re

# Both letter cases are spelled out: re.IGNORECASE and str.lower() would also
# let through some characters beyond A to Z, such as the Kelvin sign.
NAME = re.compile(r"[A-Za-z][A-Za-z0-9-]{0,19}")


def clean_name(value):
    """Return the name that the value stands for, or None if it is no name."""
    if not isinstance(value, str):
        return None
    trimmed = value.strip(" ")
    return trimmed.lower() if NAME.fullmatch(trimmed) else None
