"""Arranges a meeting."""

from __future__ import annotations

from drawing import shapes
from drawing.names import Circle


def meeting() -> Circle:
    """The next one."""
    return Circle(topic="drawing", members=3)


def table() -> shapes.Circle:
    """Where it meets."""
    return shapes.Circle(colour="red", left=1, top=2, radius=3)
