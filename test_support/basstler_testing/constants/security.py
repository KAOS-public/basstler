"""
The sources the security rules are tested on.
"""

from __future__ import annotations

from basstler.locations import PathEnumeration

from basstler_testing.constants.paths import DatasetLocation


class SecuritySnippet(PathEnumeration):
    """
    Python sources with code that is not safe to run.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "security"
    """
    The directory holding them.
    """

    WEAKNESSES = DIRECTORY / "weaknesses.py"
    """
    Weaknesses next to the safe way to do the same.
    """
