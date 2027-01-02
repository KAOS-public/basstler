"""
A module using only in annotations a class it imports behind a name of other letters.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from measures import Länge, Width


def same_width(width: Width, length: Länge) -> Width:
    """
    Takes what it returns.
    """
    return width
