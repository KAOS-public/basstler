"""
The greeting every module of the example project uses.
"""

from __future__ import annotations


def greet(person: str) -> str:
    """
    :return: A greeting for *person*.
    """
    return f"Good day {person}"
