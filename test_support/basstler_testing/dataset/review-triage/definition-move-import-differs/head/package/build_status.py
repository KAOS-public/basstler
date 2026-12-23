"""
The states of a build.
"""

from __future__ import annotations

from enum import Enum


class Status(Enum):
    """
    The state a build is in.
    """

    DONE = "succeeded"
