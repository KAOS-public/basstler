from __future__ import annotations

from . import colours
from .areas import Corner, Shape as Figure


class Drawing:
    first: Figure
    corner: Corner
    colour: colours.Colour
