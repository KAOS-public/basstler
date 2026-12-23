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
    STANDING = "standing"
    """
    Print where every session the orchestrator started stands, and the user's answers it
    has not confirmed as handled.
    """
    HANDLED = "handled"
    """
    Confirm that answers of the user were acted on.
    """
