from __future__ import annotations

from enum import StrEnum


class State(StrEnum):
    OPEN = "open"
    LATE = "late"


def is_open(state):
    return state is State.OPEN
