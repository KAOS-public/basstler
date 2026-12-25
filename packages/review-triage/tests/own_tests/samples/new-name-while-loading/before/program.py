from __future__ import annotations

from enum import StrEnum


class State(StrEnum):
    OPEN = "open"


def is_open(state):
    return True
