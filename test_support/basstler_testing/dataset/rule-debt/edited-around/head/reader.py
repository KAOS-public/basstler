"""
A module of the example.
"""

from __future__ import annotations


class Reader:
    """
    Reads attributes.
    """

    def read(self, *, owner: object, name: str) -> object:
        """
        Read one attribute.
        """
        name = name.strip()
        return getattr(owner, name)
