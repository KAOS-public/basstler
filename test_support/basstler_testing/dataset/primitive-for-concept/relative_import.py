"""
A module handing text to a class it imports from beside itself.
"""

from __future__ import annotations

from .branch import Branch


def show(branch: str) -> None:  # violation
    """
    Make one of it.
    """
    print(Branch(branch))
