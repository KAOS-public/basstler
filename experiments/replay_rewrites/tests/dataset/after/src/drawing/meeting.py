"""Arranges a meeting."""

from drawing.names import Circle


def meeting() -> Circle:
    """The next one."""
    return Circle(topic="drawing", members=3)
