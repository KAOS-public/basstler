"""
The names of the ``basstler skills`` and ``basstler hooks`` commands.
"""

from __future__ import annotations


from basstler.basstler_command import BasstlerCommand
from basstler.class_property import classproperty


class SkillsCommand(BasstlerCommand):
    """
    The ``basstler skills`` command group and its commands, by name.
    """

    @classproperty
    def group(cls) -> str:
        return "skills"

    BUILD = "build"
    """
    Write the plugin's generated files and check its skills against the playbook.
    """


class HooksCommand(BasstlerCommand):
    """
    The ``basstler hooks`` command group and its commands, by name.
    """

    @classproperty
    def group(cls) -> str:
        return "hooks"

    CHECK = "check"
    """
    Check that the plugin's hooks are live in the session running it.
    """
    GATE_COUNTS = "gate-counts"
    """
    Print how often each gate refused a tool call or broke on this machine.
    """
