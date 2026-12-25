"""
The failures of starting an agentic loop's next session.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from krrood.exceptions import DataclassException


@dataclass(kw_only=True)
class ClaudeCodeMissingError(DataclassException, FileNotFoundError):
    """
    Raised when the next session is to start on this machine, but no Claude Code command
    is on the executable search path.
    """

    executable: str
    """
    The command that was looked for.
    """

    def error_message(self) -> str:
        return f"the agentic loop found no {self.executable!r} command to start the next session with"

    def suggest_correction(self) -> str:
        return (
            "Install Claude Code's command line, or turn the loop off with "
            "/plan-item-loop off."
        )


@dataclass(kw_only=True)
class NoBranchCheckedOutError(DataclassException, LookupError):
    """
    Raised when a stage finishes in a checkout of no branch, so the loop cannot tell
    which one its next session works on.
    """

    directory: Path
    """
    The checkout.
    """

    def error_message(self) -> str:
        return f"{self.directory.as_posix()} has no branch checked out"

    def suggest_correction(self) -> str:
        return "Switch to the pull request's head branch and run the command again."
