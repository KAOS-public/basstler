"""
A module importing under TYPE_CHECKING a class it uses only in annotations.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path


def parent_directory(path: Path) -> Path:
    """
    Reads an attribute of its parameter.
    """
    directory: Path = path.parent
    return directory
