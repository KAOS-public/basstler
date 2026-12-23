"""
The names of the ``basstler orchestration`` commands.
"""

from __future__ import annotations

from basstler.basstler_command import BasstlerCommand
from basstler.class_property import classproperty

# %% the commands


class OrchestrationCommand(BasstlerCommand):
    """
    The ``basstler orchestration`` command group and its commands, by name.
    """

    @classproperty
    def group(cls) -> str:
        return "orchestration"

    DELEGATION = "delegation"
    """
    Print the delegation a child session of an orchestrator session is started with.
    """
    DECIDE_AHEAD = "decide-ahead"
    """
    Say whether a question waits for the user, and print its record.
    """
