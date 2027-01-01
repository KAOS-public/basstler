"""
A module with a class inside a class and one inside a function.
"""

from __future__ import annotations


class Outer:
    """
    A class at module level.
    """

    class Inner:
        """
        A class inside a class.
        """


def build() -> type:
    """
    :return: A class defined inside the function.
    """

    class Local:
        """
        A class inside a function.
        """

    return Local
