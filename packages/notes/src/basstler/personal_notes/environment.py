"""
The environment variables the saves of the notes set and read.
"""

from __future__ import annotations

from basstler.locations import BasstlerShellVariable


class NotesBasstlerVariable(BasstlerShellVariable):
    """
    The shell configuration's variables the saves of the notes set and read.
    """

    PUSHING_NOTES = "BASSTLER_PUSHING_NOTES"
    """
    Set for what a push of the notes branch starts, the project's hooks among it, whose
    own pushes of that branch run no hooks.
    """
