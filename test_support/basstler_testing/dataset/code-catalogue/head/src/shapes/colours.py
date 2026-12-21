from __future__ import annotations

from enum import StrEnum


class Colour(StrEnum):
    RED = "red"
    BLUE = "blue"


def default_colour():  # the brand's
    return Colour.RED
