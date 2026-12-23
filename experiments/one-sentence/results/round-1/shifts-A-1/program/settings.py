"""Reading the settings of a job: the words <key>=<value> on its line."""
import re

from durations import parse_minutes_within
from names import check_name, skill_keys

PRIORITY = re.compile(r"[0-9]")
LATEST_TIME = 99999  # minutes


def parse_priority(value):
    if not PRIORITY.fullmatch(value):
        raise ValueError
    return int(value)


def parse_point_in_time(value):
    return parse_minutes_within(value, 0, LATEST_TIME)


def parse_needs(value):
    return skill_keys(value.split(","))


def parse_worker_name(value):
    check_name(value)
    return value  # as written, for the report of an unknown worker


# Each setting sets one field of Job, to what its parser makes of the value.
# Keys are lower case, and are compared as they are written.
SETTINGS = {
    "prio": ("priority", parse_priority),
    "after": ("earliest_start", parse_point_in_time),
    "due": ("due", parse_point_in_time),
    "needs": ("needs", parse_needs),
    "on": ("on", parse_worker_name),
}


def add_setting(values, word):
    """Add what the setting word says to values, the fields set so far."""
    key, _, value = word.partition("=")
    if key not in SETTINGS:
        raise ValueError(f"unknown setting {word}")
    field, parser = SETTINGS[key]
    if field in values:
        raise ValueError(f"repeated setting {word}")
    try:
        values[field] = parser(value)
    except ValueError:
        raise ValueError(f"bad setting {word}") from None
