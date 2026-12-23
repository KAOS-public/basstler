"""
The names of the ``basstler cross-file-rules`` commands.
"""

from __future__ import annotations

from basstler.basstler_command import BasstlerCommand
from basstler.class_property import classproperty


class CrossFileRulesCommand(BasstlerCommand):
    """
    The ``basstler cross-file-rules`` command group and its commands, by name.
    """

    @classproperty
    def group(cls) -> str:
        """
        :attr:`BasstlerCommand.group`, naming the rules the commands apply.
        """
        return "cross-file-rules"

    SURVEY = "survey"
    """
    List what breaks the rules in a commit.
    """
    FIX = "fix"
    """
    Rewrite what breaks a rule where the source shows the change is safe.
    """
