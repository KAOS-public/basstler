"""How names of every kind are formed and compared."""

import re

from faults import Fault

NAME = re.compile(r"[A-Za-z0-9_-]{1,20}")


def is_name(word):
    return NAME.fullmatch(word) is not None


def check_name(word):
    if not is_name(word):
        raise Fault(f"bad name {word}")


def name_key(word):
    """Words with equal keys are the same name, whatever their case.

    Names are ASCII. Other words stay as they are, because lower() turns a
    few of them into ASCII, such as the Kelvin sign into "k".
    """
    return word.lower() if word.isascii() else word


def name_keys(words):
    """Return the keys of the names, each once."""
    return frozenset(map(name_key, words))
