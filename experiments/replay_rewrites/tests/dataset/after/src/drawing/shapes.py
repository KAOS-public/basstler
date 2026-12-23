"""Shapes on a canvas."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class Placed:
    """A thing with a place."""

    left: int
    top: int


@dataclass(frozen=True, kw_only=True)
class Coloured:
    """A thing with a colour."""

    colour: str


@dataclass(frozen=True, kw_only=True)
class Circle(Placed, Coloured):
    """A round shape."""

    radius: int

    @classmethod
    def from_diameter(cls, *, diameter: int) -> Circle:
        """Build a red one."""
        return cls(colour="red", left=0, top=0, radius=diameter // 2)

    def moved(self, *, right: int, down: int) -> Circle:
        """Move it."""
        return Circle(
            colour=self.colour,
            left=self.left + right,
            top=self.top + down,
            radius=self.radius,
        )

    def turned(self, *, degrees: int) -> Circle:
        """Turn it, which nobody sees."""
        return self
