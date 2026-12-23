"""
What to say to people.
"""

from __future__ import annotations

import os


# %% what is said


def greeting(*, name: str) -> str:
    """
    :param name: Somebody.
    :return: What to say when they arrive.
    """
    return "Hello " + name


def place() -> str:
    """
    :return: Where they arrive.
    """
    return os.getcwd()


def farewell(*, name: str) -> str:
    """
    :param name: Somebody.
    :return: What to say when they leave.
    """
    return "Goodbye " + name + "." + place()
