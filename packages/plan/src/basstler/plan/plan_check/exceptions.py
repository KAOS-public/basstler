"""
The refusals of a ``basstler plan-check`` command.
"""

from __future__ import annotations

from dataclasses import dataclass

from krrood.exceptions import DataclassException

from basstler.class_property import classproperty
from basstler.exit_codes import CommandFailure, ExitCode

# %% exit statuses


class PlanCheckExitCode(ExitCode):
    """
    What a ``basstler plan-check`` command's exit status tells its caller.
    """

    SUCCESS = 0
    """
    The command did what it was asked, whether or not it found faults.
    """

    UNKNOWN_REPORT = 3
    """
    A fingerprint names no report, so nothing was said no to.
    """

    NOT_EVERYTHING_READ = 4
    """
    Something a check needs could not be read, so faults may be missing from its report.
    """


# %% refusals


@dataclass(kw_only=True)
class UnknownReportError(CommandFailure, DataclassException, LookupError):
    """
    Raised when a fingerprint a person says no to is of no report.
    """

    fingerprints: tuple[str, ...]
    """
    Those that are not known.
    """

    @classproperty
    def exit_code(cls) -> PlanCheckExitCode:
        """:return: The status this kind of error ends a command with."""
        return PlanCheckExitCode.UNKNOWN_REPORT

    def error_message(self) -> str:
        return f"no report has the fingerprint {', '.join(self.fingerprints)}"

    def suggest_correction(self) -> str:
        return (
            "Copy the fingerprint from the brackets of a report `basstler plan-check` "
            "prints now. Nothing was saved."
        )
