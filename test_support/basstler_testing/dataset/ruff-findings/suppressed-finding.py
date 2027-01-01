"""
A module whose nesting is a deliberate exception, marked for ruff.
"""

from __future__ import annotations


def both(first: bool, second: bool) -> bool:
    """
    Keeps two conditions apart on purpose.
    """
    if first:  # noqa: SIM102
        if second:
            return True
    return False
