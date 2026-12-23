"""The settings of a job: words `<key>=<value>` on its line, after the length.

A new setting needs a field in `Job` and an entry in `SETTINGS`.
"""

import re

from faults import Fault
from names import is_name
from times import read_point
from workers import skill_set

PRIORITY = re.compile(r"[0-9]")


def read_priority(value):
    """The priority, or None if the value is not one digit."""
    return int(value) if PRIORITY.fullmatch(value) else None


def read_skills(value):
    """The skills, or None if the value is not names separated by commas."""
    words = value.split(",")
    return skill_set(words) if all(map(is_name, words)) else None


def read_worker_name(value):
    """The name as written, or None if the value is not formed like one."""
    return value if is_name(value) else None


# For each key: its field in `Job` and the function reading its value,
# which returns None for a bad one. Keys are matched exactly: lower case only.
SETTINGS = {
    "prio": ("priority", read_priority),
    "after": ("after", read_point),
    "due": ("due", read_point),
    "needs": ("skills", read_skills),
    "on": ("only_worker", read_worker_name),
}


def is_setting(word):
    return "=" in word


def add_setting(word, values):
    """Put the setting `word` into `values`, the settings of its line so far.

    A repeated setting with a bad value is reported as bad.
    """
    key, _, text = word.partition("=")
    if key not in SETTINGS:
        raise Fault(f"unknown setting {word}")
    field, read = SETTINGS[key]
    value = read(text)
    if value is None:
        raise Fault(f"bad setting {word}")
    if field in values:
        raise Fault(f"repeated setting {word}")
    values[field] = value
