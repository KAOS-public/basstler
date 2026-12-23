"""Checks and normalizes the values that commands carry."""

from tracker.errors import require

STATES = ("open", "doing", "done")
ROLES = ("member", "guest")


def title(text):
    text = text.strip()
    require(text, "bad_value")
    return text


def label(text):
    text = text.strip().lower()
    require(text, "bad_value")
    return text


def one_of(value, allowed):
    require(value in allowed, "bad_value")
    return value


def whole_number(value, least, most=None):
    require(isinstance(value, int) or value.is_integer(), "bad_value")
    require(value >= least and (most is None or value <= most), "bad_value")
    return int(value)
