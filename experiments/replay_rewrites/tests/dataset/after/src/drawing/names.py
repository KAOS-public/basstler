"""Other things of the same names."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class Circle:
    """People who meet."""

    topic: str
    members: int

    def turned(self, *, topic: str) -> Circle:
        """Turn to another topic."""
        return Circle(topic=topic, members=self.members)
