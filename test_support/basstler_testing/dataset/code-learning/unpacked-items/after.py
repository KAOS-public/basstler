"""
Sorts names with a last one.
"""

from __future__ import annotations


def last_name(names: list[str]) -> str:
    """
    :return: The last of *names*.
    """
    return max((*names, "", " "))
