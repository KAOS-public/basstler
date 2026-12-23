"""Checks and tidies single values of a command; a bad one is `bad_value`."""
from .errors import refuse_if

NAME_LENGTH = 12


def title(value):
    text = value.strip()
    refuse_if(not text, "bad_value")
    return text


def reference(value):
    """A name that points at something which should already exist."""
    return value.strip()


def new_name(value):
    """A name under which something is added."""
    name = value.strip()
    refuse_if(not 1 <= len(name) <= NAME_LENGTH, "bad_value")
    return name


def label(value):
    text = value.strip().lower()
    refuse_if(not text, "bad_value")
    return text


def new_label(value):
    return new_name(label(value))


def whole(minimum, maximum=float("inf")):
    def parse(value):
        is_whole = isinstance(value, int) or value.is_integer()
        refuse_if(not (is_whole and minimum <= value <= maximum), "bad_value")
        return int(value)
    return parse


def one_of(*choices):
    def parse(value):
        refuse_if(value not in choices, "bad_value")
        return value
    return parse


def nullable(parse):
    return lambda value: None if value is None else parse(value)
