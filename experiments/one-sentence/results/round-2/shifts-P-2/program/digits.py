"""Numbers as they are written in the text and in the arguments."""

import re


def parse_positive(word, most_digits):
    """Return the number, or None unless it is 1 or more in ASCII digits."""
    if not re.fullmatch(f"[0-9]{{1,{most_digits}}}", word):
        return None
    return int(word) or None


def parse_digit(word):
    """Return the number, or None unless it is one ASCII digit."""
    return int(word) if re.fullmatch("[0-9]", word) else None
