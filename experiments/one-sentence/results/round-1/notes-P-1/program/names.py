"""Names of recipes, ingredients and the like: how they are spelled and compared."""

import re

from amounts import BLANKS


def tidy_name(written):
    """Return the name as it is printed: exactly one space between words."""
    return re.sub(f"[{BLANKS}]+", " ", written.strip(BLANKS))


def name_key(name):
    """Return what is equal for two names exactly if they are the same."""
    # Not casefold, which would make "ß" the same as "ss".
    return tidy_name(name).lower()


def first_spellings(names):
    """Return by name key how each name is written where it stands first."""
    spellings = {}
    for name in names:
        spellings.setdefault(name_key(name), name)
    return spellings


def line_order(name, unit=None):
    """Return the sort key of a gathered line, from what is printed on it."""
    # Strings compare by Unicode number, and no unit is before every unit.
    return name_key(name), unit or ""
