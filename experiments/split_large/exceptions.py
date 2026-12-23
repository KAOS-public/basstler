"""
What can be wrong with how a row is asked for.
"""

from __future__ import annotations

from dataclasses import dataclass

from krrood.exceptions import DataclassException


@dataclass
class UndescribedPullRequestBelow(DataclassException):
    """
    Raised when a row stands on more open pull requests than its description says.
    """

    commits: tuple[str, ...]
    """
    The heads of the pull requests it stands on.
    """

    described: tuple[str, ...]
    """
    The pull requests the description has a part for.
    """

    def error_message(self) -> str:
        return (
            f"The row stands on {len(self.commits)} open pull requests, but the "
            f"description has a part for {', '.join(self.described) or 'none'}."
        )

    def suggest_correction(self) -> str:
        return "Describe each in a [[below]] table."
