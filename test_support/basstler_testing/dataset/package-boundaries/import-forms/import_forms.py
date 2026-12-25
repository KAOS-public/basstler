"""
Every form of import statement ruff lets this repository write, in a file only read.
"""

from __future__ import annotations

import os.path as system_path
from collections.abc import (
    Iterator,
    Mapping as ReadOnlyMapping,
)
from typing import TYPE_CHECKING

from . import sibling
from ..parent import cousin

if TYPE_CHECKING:
    import json

from pathlib import PurePath

__all__ = [
    "Iterator",
    "PurePath",
    "ReadOnlyMapping",
    "cousin",
    "json",
    "sibling",
    "system_path",
]
