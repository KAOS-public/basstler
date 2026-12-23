"""
The files the package names.
"""

from __future__ import annotations

from pathlib import Path

from basstler.locations import PathEnumeration


class NotesLocation(PathEnumeration):
    """
    Where notes are kept.
    """

    NOTES = Path("notes.md")
    """
    The notes themselves.
    """
