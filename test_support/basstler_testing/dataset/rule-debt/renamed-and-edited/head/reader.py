"""
A module of the example.
"""

from __future__ import annotations


class AttributeReader:
    """
    Reads attributes.
    """

    def read_attribute(self, *, owner: object, name: str) -> object:
        """
        Read one attribute.
        """
        return getattr(owner, name.strip())
