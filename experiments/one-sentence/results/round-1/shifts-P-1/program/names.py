"""How names of every kind are formed and compared."""

import re

from faults import Fault

NAME = re.compile(r"[A-Za-z0-9_-]{1,20}")


def check_name(word):
    if not NAME.fullmatch(word):
        raise Fault(f"bad name {word}")


def name_key(word):
    """Return what is equal for two words exactly if they are the same name.

    Names are ASCII. Other words are left alone, because lowering them can turn
    them into a name: the Kelvin sign becomes an ordinary k.
    """
    return word.lower() if word.isascii() else word


def name_keys(words):
    """Return the keys of the names, each once, as for a set of skills."""
    return frozenset(map(name_key, words))
