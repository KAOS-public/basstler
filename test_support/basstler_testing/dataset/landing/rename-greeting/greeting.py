"""
The greeting every module of the example project uses.
"""

from __future__ import annotations


def welcome(name: str) -> str:
    """
    :return: A greeting for *name*.
    """
    return f"Hello {name}"
