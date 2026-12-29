"""
A module outside core, which loads matplotlib.
"""

from __future__ import annotations

import matplotlib


def name_library() -> str:
    """
    :return: The name of the library that draws.
    """
    return matplotlib.__name__
