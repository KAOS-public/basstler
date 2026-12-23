"""
Tells branches from other values.
"""

from __future__ import annotations

from package.branch import Branch


def is_branch(value: object) -> bool:
    """
    :param value: Any value.
    :return: Whether it is a branch.
    """
    return isinstance(value, Branch)
