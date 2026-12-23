"""Arranges a meeting."""

from __future__ import annotations

from drawing import shapes
from drawing.names import Circle


def meeting() -> Circle:
    """The next one."""
    return Circle("drawing", 3)


def table() -> shapes.Circle:
    """Where it meets."""
    return shapes.Circle("red", 1, 2, 3)
