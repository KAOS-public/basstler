"""
The sample change the splitting tests cut: one module in four versions.
"""

from __future__ import annotations

from pathlib import Path

from basstler.locations import PathEnumeration
from basstler.text_file import TextFile


class GreetingSample(PathEnumeration):
    """
    The versions of the sample's one module, and the description of its cut.
    """

    BASE = Path(__file__).parent / "dataset/greeting/base.py"
    """
    The module before the change.
    """

    AFTER_FIRST_PART = Path(__file__).parent / "dataset/greeting/after_first_part.py"
    """
    The module with only the first part of the change in.
    """

    AFTER_SECOND_PART = Path(__file__).parent / "dataset/greeting/after_second_part.py"
    """
    The module with the first two parts in.
    """

    HEAD = Path(__file__).parent / "dataset/greeting/head.py"
    """
    The module after the change.
    """

    CUT = Path(__file__).parent / "dataset/greeting/cut.toml"
    """
    The description cutting the change into three parts, with two entries that name
    nothing the head holds.
    """

    @property
    def text(self) -> str:
        """
        The file's content.
        """
        return TextFile(path=self).read()


class PageSample(PathEnumeration):
    """
    The cut a page is written for, and the sizes of its parts.
    """

    CUT = Path(__file__).parent.parent / "capability.toml"
    """
    The description.
    """

    PARTS = Path(__file__).parent.parent / "data/capability-parts.json"
    """
    The measured parts.
    """
