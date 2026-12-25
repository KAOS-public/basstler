"""Names of jobs and workers, and the fault of a text that holds them."""

import re

NAME = re.compile(r"[A-Za-z0-9_-]{1,20}")


class TextFault(Exception):
    """A fault in the text of the jobs."""


def name_key(word):
    """Return what names are compared by: upper and lower case are the same.

    A word that is not ASCII is no name, and stays as it is, so that it
    never matches one (the Kelvin sign would become k).
    """
    return word.lower() if word.isascii() else word


def is_name(word):
    return NAME.fullmatch(word) is not None


def check_name(word):
    if not is_name(word):
        raise TextFault(f"bad name {word}")
    return word
