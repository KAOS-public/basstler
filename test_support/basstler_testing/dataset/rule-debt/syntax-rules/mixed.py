"""
A module of the example.
"""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass, field


@dataclass(kw_only=True)
class NeverChanges(ABC):
    """
    Breaks the rule on frozen dataclasses.
    """

    size: int


@dataclass(frozen=True)
class Frozen:
    """
    Keeps it.
    """

    size: int


@dataclass
class Collects:
    """
    Changes itself, so it may stay mutable.
    """

    parts: list[int] = field(default_factory=list)

    def add_part(self, part: int) -> None:
        """
        Add a part.
        """
        self.parts.append(part)


@dataclass
class Child(Collects):
    """
    May be mutable because of its base.
    """


def catches() -> None:
    """
    Breaks the rule on try-except.
    """
    try:
        print(1)
    except OSError:
        return


def cleans_up() -> None:
    """
    Catches nothing.
    """
    try:
        print(1)
    finally:
        print(2)


def reads(owner: object, name: str) -> object:
    """
    Breaks the rule on getattr.
    """
    return getattr(owner, name)


@dataclass
class Clock:
    """
    Is set from outside, so it may stay mutable.
    """

    hour: int


def set_clock(clock: Clock) -> None:
    """
    Changes the clock.
    """
    clock.hour = 1
