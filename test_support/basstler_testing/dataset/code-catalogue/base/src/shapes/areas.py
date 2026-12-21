"""
Figures with an area.
"""

from __future__ import annotations

import dataclasses
import functools
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Annotated, ClassVar, Literal

import numpy

from shapes import colours
from shapes.colours import Colour

if TYPE_CHECKING:
    from shapes.missing import Absent
    from shapes.unparsable import Conflicted

Corners = tuple["Corner", ...]
"""
The corners of a figure.
"""


@dataclass(frozen=True)
class Corner:
    """
    A point where two sides meet.
    """

    x: float
    y: float = 0.0


class Shape(ABC):
    """
    Anything with an area.
    """

    @property
    @abstractmethod
    def area(self) -> float:
        """
        How much of the plane it covers.
        """

    def grown(self, factor: float, /, *offsets, about: Corner | None = None) -> Shape:
        return self


@dataclasses.dataclass(kw_only=True)
class Polygon(Shape):
    corners: Corners
    colour: Colour = Colour.RED
    """
    What it is filled with.
    """
    fill: colours.Colour = field(default=Colour.BLUE, init=False)
    known: ClassVar[dict[str, Polygon]] = {}
    side: Literal["left"] | None = None
    weights: Annotated[numpy.ndarray, "kilograms"] | None = None

    def __post_init__(self):
        self.cached_area: float = 0.0
        self.label = "polygon"

    @functools.cached_property
    def area(self) -> float:
        # half the cross products
        return sum(corner.x for corner in self.corners) / 2


class Square(Polygon, metaclass=type(ABC)):
    @property
    def owner(self) -> Absent | Conflicted: ...

    @owner.setter
    def owner(self, value) -> None: ...


def identity(value: Corner) -> Corner:
    """
    Give it back.
    """
    return value


async def largest[S: Shape](*shapes: S, **options: int | str) -> S:
    def area_of(shape: S) -> float:
        return shape.area

    return max(shapes, key=area_of)
