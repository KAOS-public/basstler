"""
The names of the ``basstler code-modification`` commands.
"""

from __future__ import annotations

from basstler.basstler_command import BasstlerCommand
from basstler.class_property import classproperty


class CodeModificationCommand(BasstlerCommand):
    """
    The ``basstler code-modification`` command group and its commands, by name.
    """

    @classproperty
    def group(cls) -> str:
        """
        The name the command group is invoked by.
        """
        return "code-modification"

    RELOCATE_IMPORT = "relocate-import"
    """
    Import a name from the module it moved to in every Python file given.
    """
