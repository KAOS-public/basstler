"""
Joins three parts of a path as text.
"""

from __future__ import annotations

import os
from pathlib import Path

separator = os.sep


def style_sheet(root: str, theme: str) -> str:
    """
    :return: The style sheet of *theme*.
    """
    return Path(root, theme, "site.css")
