"""
The errors landing a checked batch ends with.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from basstler.class_property import classproperty
from basstler.landing.exit_codes import LandingExitCode
from basstler.stack.exceptions import StackError


class RefusalReason(StrEnum):
    """
    Why a checked batch may not land.
    """

    NOT_PASSED = "the check did not pass"
    NO_STEP_PASSED = "a step failed, or none ran"
    BASE_MOVED = "the base branch moved since the check"
    HEAD_MOVED = "a pull request's head moved since the check"
    TREE_DIFFERS = "the merged tree is not the one checked"


@dataclass(kw_only=True)
class LandingRefusedError(StackError, ValueError):
    """
    Raised when what was checked is not what would land.
    """

    @classproperty
    def exit_code(cls) -> LandingExitCode:
        return LandingExitCode.LANDING_REFUSED

    reasons: tuple[RefusalReason, ...]
    """
    Every reason found.
    """

    def error_message(self) -> str:
        return f"nothing was landed: {'; '.join(self.reasons)}"

    def suggest_correction(self) -> str:
        return "Check the pull requests again with `basstler land batch`."


@dataclass(kw_only=True)
class DestinationNotLocalError(StackError, ValueError):
    """
    Raised when a batch would be landed anywhere but in a bare repository on this
    machine.
    """

    @classproperty
    def exit_code(cls) -> LandingExitCode:
        return LandingExitCode.DESTINATION_NOT_LOCAL

    destination: Path
    """
    The destination given.
    """

    def error_message(self) -> str:
        return f"{self.destination.as_posix()} is not a bare repository on this machine"

    def suggest_correction(self) -> str:
        return (
            "Give the directory of a bare clone; this command never merges on GitHub."
        )
