"""Names: how titles, ingredients and all other names are written and compared.

Commands, marks and units are not names.
"""

import re

# What separates words. Other white space belongs to a word.
BLANKS = " \t"
BLANK_RUN = re.compile(f"[{BLANKS}]+")


def tidy_name(text):
    """Return a name as it is printed: as written, one space between words."""
    return BLANK_RUN.sub(" ", text.strip(BLANKS))


def name_key(name):
    """Return what is equal for two names exactly if they are the same."""
    # Small letters, not casefold(): "ß" is not "SS".
    return tidy_name(name).lower()
