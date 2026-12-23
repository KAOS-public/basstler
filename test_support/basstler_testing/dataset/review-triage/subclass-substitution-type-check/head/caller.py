"""
Tells branches from other values.
"""

from __future__ import annotations

from package.named_branch import NamedBranch


def is_branch(value: object) -> bool:
    """
    :param value: Any value.
    :return: Whether it is a branch.
    """
    return isinstance(value, NamedBranch)
