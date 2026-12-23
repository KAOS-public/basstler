"""The engine."""

from __future__ import annotations

DISPLACEMENT = 1600


class Engine:
    """Turns fuel into motion."""

    def start(self) -> str:
        """Start turning."""
        return "running"

    def stop(self) -> str:
        """Stop turning."""
        return "still"
