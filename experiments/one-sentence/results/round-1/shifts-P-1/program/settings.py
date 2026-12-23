"""The settings of a job: the words <key>=<value> on its line.

A new setting is added to SETTINGS, with the function that turns its value into
what it stands for, or raises ValueError.
"""

import re

from faults import Fault
from names import check_name, name_keys
from times import parse_minutes

PRIORITY = re.compile(r"[0-9]")
LATEST_POINT = 99999  # minutes


def parse_priority(value):
    if not PRIORITY.fullmatch(value):
        raise ValueError(value)
    return int(value)


def parse_point(value):
    """Return the point in time that the value of a setting gives."""
    minute = parse_minutes(value)
    if minute > LATEST_POINT:
        raise ValueError(value)
    return minute


def parse_name(value):
    """Return the name that a value or a part of it is, as written."""
    try:
        check_name(value)
    except Fault as fault:
        # Here the whole setting is at fault, not one name.
        raise ValueError(value) from fault
    return value


def parse_skills(value):
    """Return the skills that a value <skill>,<skill>,... names."""
    return name_keys([parse_name(skill) for skill in value.split(",")])


SETTINGS = {
    "prio": parse_priority,
    "after": parse_point,
    "due": parse_point,
    "needs": parse_skills,
    "on": parse_name,
}


def is_setting(word):
    return "=" in word


def add_setting(word, settings):
    """Add what the word sets to the settings of its line, keyed by its key."""
    key, _, value = word.partition("=")
    if key not in SETTINGS:
        raise Fault(f"unknown setting {word}")
    if key in settings:
        raise Fault(f"repeated setting {word}")
    try:
        settings[key] = SETTINGS[key](value)
    except ValueError as error:
        raise Fault(f"bad setting {word}") from error
