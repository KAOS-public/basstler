"""Shapes on a canvas."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Placed:
    """A thing with a place."""

    left: int
    top: int


@dataclass(frozen=True)
class Coloured:
    """A thing with a colour."""

    colour: str


@dataclass(frozen=True)
class Circle(Placed, Coloured):
    """A round shape."""

    radius: int

    @classmethod
    def of_diameter(cls, diameter: int) -> Circle:
        """Build a red one."""
        return cls("red", 0, 0, diameter // 2)

    def moved(self, right: int, down: int) -> Circle:
        """Move it."""
        return Circle(self.colour, self.left + right, self.top + down, self.radius)

    def turned(self, degrees: int) -> Circle:
        """Turn it, which nobody sees."""
        return self
