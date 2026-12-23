"""Which requirement the program behaves after, for behaviour that changed later."""

import os
from enum import IntEnum


class Step(IntEnum):
    """The number of the requirement that brought something."""

    AMOUNTS = 2
    NUMBERS = 4
    NAMES = 5
    LISTS = 6
    BUY = 7
    SERVES = 8
    SCALE = 9
    TIME = 10
    JSON = 11
    ONLY = 12
    TAGS = 13
    OPTIONAL = 14
    UNITS = 15
    ALL_ERRORS = 16
    NESTED = 17
    STOCK = 18
    PLAN = 19
    BRACES = 20


def reached(step):
    """Whether the program already does what this requirement says."""
    return int(os.environ.get("REFERENCE_STEP") or max(Step)) >= step
