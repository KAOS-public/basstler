from __future__ import annotations

from collections import namedtuple

import shapes
from shapes.areas import Shape


class Report:
    shape: Shape


class Titled(shapes.Shape, namedtuple("Titles", "title")):
    corner: shapes.areas.Corner
