"""
A module after a change.
"""

from __future__ import annotations

import os

LIMIT = 2


def same(value: int) -> int:
    """
    Reworded, with a comment.
    """
    return value  # unchanged


def body(value: int) -> int:
    return value + 1


def signature(value: int, other: int) -> int:
    return value


def added() -> str:
    return os.sep


class Fields:
    first: int
    second: int

    def method(self) -> int:
        def within() -> int:
            return 2

        return within()


class Methods:
    def kept(self) -> None:
        pass

    def new_method(self) -> None:
        pass
