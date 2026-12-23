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
        return getattr(owner, name)

    def read_twice(self, *, owner: object, name: str) -> object:
        """
        Read one attribute.
        """
        return [getattr(owner, name), name]
