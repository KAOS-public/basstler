"""Names of things in the text: how they are formed and compared."""

import re

from faults import Fault

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,19}")


def name_key(word):
    """What two words naming the same thing share: case makes no difference.

    Compare names of any kind by this, and print them as they are spelled where
    the thing is introduced. Names are ASCII, so no other word is changed: some
    other characters, like the Kelvin sign, would turn into ASCII letters.
    """
    return word.lower() if word.isascii() else word


def is_name(word):
    return NAME.fullmatch(word) is not None


def check_name(word):
    if not is_name(word):
        raise Fault(f"bad name {word}")
