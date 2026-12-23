"""Names: what forms one, and when two are the same."""
import re

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,19}")


def name_key(word):
    """Return what a name is compared by: two spellings of a name share it.

    Every kind of name, from the text or the arguments, is compared by this.
    """
    # Names are ASCII. Lowering other words could turn them into names, as the
    # Kelvin sign lowers to k.
    return word.lower() if word.isascii() else word


def check_name(word):
    if not NAME.fullmatch(word):
        raise ValueError(f"bad name {word}")


def skill_keys(words):
    """Check the names of skills from left to right and return their keys."""
    for word in words:
        check_name(word)
    return frozenset(map(name_key, words))
