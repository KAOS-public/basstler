"""
Values judged by another project's list.
"""

from __future__ import annotations


def send(order: str, branch: str) -> None:  # violation
    """
    Send it.
    """
    print(order, branch)
