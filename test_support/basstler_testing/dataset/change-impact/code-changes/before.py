"""
A module before a change.
"""

from __future__ import annotations

LIMIT = 1


def same(value: int) -> int:
    """
    Reworded.
    """
    return value


def body(value: int) -> int:
    return value


def signature(value: int) -> int:
    return value


def removed() -> None:
    pass


class Fields:
    first: int

    def method(self) -> int:
        def within() -> int:
            return 1

        return within()


class Methods:
    def kept(self) -> None:
        pass


class Gone:
    def method(self) -> None:
        pass
