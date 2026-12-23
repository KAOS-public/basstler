"""
What to say to people.
"""

from __future__ import annotations

from enum import StrEnum

from words.places import place

# %% how a sentence ends


class Ending(StrEnum):
    """
    How a sentence ends.
    """

    PLAIN = "."
    """
    Calmly.
    """

    LOUD = "!"
    """
    Loudly.
    """


# %% what is said


def greeting(*, name: str) -> str:
    """
    :param name: Somebody.
    :return: What to say when they arrive.
    """
    return "Hello " + name + Ending.LOUD


def farewell(*, name: str) -> str:
    """
    :param name: Somebody.
    :return: What to say when they leave.
    """
    return "Goodbye " + name + Ending.PLAIN + place()
