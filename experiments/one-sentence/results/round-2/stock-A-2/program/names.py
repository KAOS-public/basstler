"""What counts as a name, of an item, a place or anything else."""
import re

from fields import BadField

# Both cases are spelled out and the text is lowered only after the match,
# because lower() and re.IGNORECASE turn some other letters into a to z.
NAME = re.compile(r"[A-Za-z][A-Za-z0-9-]{0,19}")


class BadName(BadField):
    """The value under a field of a request is not a name."""

    error = "bad-name"


def read_name(request, field):
    """Return the name under the field, without outer spaces and in small letters.

    Raise BadName if there is no valid name there.
    """
    value = request.get(field)
    if isinstance(value, str):
        trimmed = value.strip(" ")
        if NAME.fullmatch(trimmed):
            return trimmed.lower()
    raise BadName(field)
