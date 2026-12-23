"""Names: how they are printed, and when two are the same.

Every name read from a text or a call goes through tidy_name. Names are
compared by name_key only. Commands, marks and units are not names.
"""

import re

from amounts import BLANKS


def tidy_name(written):
    """Return a name as it is printed: one space between its words."""
    return re.sub(rf"[{BLANKS}]+", " ", written.strip(BLANKS))


def name_key(name):
    """Return what is equal for two names exactly if they are the same."""
    # lower, not casefold: ß is not SS.
    return tidy_name(name).lower()
