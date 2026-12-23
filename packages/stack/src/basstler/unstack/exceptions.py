"""
What can go wrong when a pull request is taken out of its stack.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.class_property import classproperty
from basstler.exit_codes import StackExitCode
from basstler.stack.exceptions import StackError


@dataclass(kw_only=True)
class PullRequestNotStackedError(StackError, LookupError):
    """
    Raised when a pull request asked about is not opened on another open one.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        return StackExitCode.USAGE

    pull_request_number: int
    """
    The pull request's number.
    """

    def error_message(self) -> str:
        return f"#{self.pull_request_number} is not stacked on an open pull request."

    def suggest_correction(self) -> str:
        return (
            "It waits for no other one: name a stacked pull request, or none for all."
        )
