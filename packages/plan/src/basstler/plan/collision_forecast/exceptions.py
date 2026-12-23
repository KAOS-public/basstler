"""
What a collision forecast cannot be made from.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.class_property import classproperty
from basstler.exit_codes import CommandFailure, ExitCode
from krrood.exceptions import DataclassException


class PlanStartExitCode(ExitCode):
    """
    What a ``basstler plan`` command's exit status tells its caller.
    """

    SUCCESS = 0
    """
    The command did what it was asked.
    """

    UNKNOWN_WORK = 3
    """
    No plan holds an item the command was given.
    """


@dataclass(kw_only=True)
class UnknownWorkError(CommandFailure, DataclassException, LookupError):
    """
    Raised when running work is named that no plan of the repository holds.
    """

    @classproperty
    def exit_code(cls) -> PlanStartExitCode:
        """:return: The status this kind of error ends a command with."""
        return PlanStartExitCode.UNKNOWN_WORK

    named: str
    """
    How the work was named.
    """

    def error_message(self) -> str:
        return f"no plan of this repository holds {self.named!r}"

    def suggest_correction(self) -> str:
        return (
            "Name the work as <plan-id>/<item-id>, or by the number of the pull request "
            "its item records."
        )
