"""The <key>=<value> words that a job line may hold."""

from digits import parse_digit
from faults import Fault
from names import is_name, name_keys
from times import parse_minutes

LATEST_POINT = 99999  # in minutes


def parse_point(word):
    """Return the point in time in minutes, or None for a faulty word."""
    minutes = parse_minutes(word)
    if minutes is None or minutes > LATEST_POINT:
        return None
    return minutes


def parse_worker(word):
    """Return the worker's name as written, or None for a faulty word."""
    return word if is_name(word) else None


def parse_skills(word):
    """Return the keys of skills joined by commas, or None for a faulty word."""
    skills = word.split(",")
    if not all(map(is_name, skills)):
        return None
    return name_keys(skills)


# Each key with the reader of its value, which returns None for a bad one.
VALUE_PARSERS = {
    "prio": parse_digit,
    "after": parse_point,
    "due": parse_point,
    "needs": parse_skills,
    "on": parse_worker,
}


def is_setting(word):
    return "=" in word


def add_setting(word, settings):
    """Add the value of the word to the settings of its line, under its key."""
    key, _, value_word = word.partition("=")
    if key not in VALUE_PARSERS:
        raise Fault(f"unknown setting {word}")
    if key in settings:
        raise Fault(f"repeated setting {word}")
    value = VALUE_PARSERS[key](value_word)
    if value is None:
        raise Fault(f"bad setting {word}")
    settings[key] = value
