"""
The states of a task.
"""

from __future__ import annotations

from enum import Enum


class Status(Enum):
    """
    The state a task is in.
    """

    DONE = "closed"
