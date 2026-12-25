"""The one rule for all names that users invent."""

LONGEST = 20


class BadName(Exception):
    """A text that had to be a name and is none; holds the text as written."""


def is_name(text):
    """Tell if it is a letter, then letters, digits or "-", not too long."""
    return (len(text) <= LONGEST and text[:1].isalpha()
            and all(c.isalpha() or c.isdecimal() or c == "-" for c in text))


def key(name):
    """Return what is equal for names that differ in capital and small letters.

    Raises BadName if the text is no name.
    """
    if not is_name(name):
        raise BadName(name)
    return name.lower()
