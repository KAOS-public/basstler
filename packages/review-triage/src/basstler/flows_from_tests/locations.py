"""
The files drawing the flows of a change writes.
"""

from __future__ import annotations

from pathlib import Path

from basstler.locations import PathEnumeration


class FlowsOutput(PathEnumeration):
    """
    The files written into the output directory.
    """

    PAGE = Path("flows.html")
    """
    The page.
    """

    DOCUMENT = Path("flows.json")
    """
    The same content as JSON.
    """
