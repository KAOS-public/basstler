"""
Why the check cannot be made at all.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class GitFailed(Exception):
    """
    A git command that the check needs did not work.
    """

    command: str
    """
    What followed ``git``.
    """

    message: str
    """
    What git said.
    """

    def __str__(self) -> str:
        """:return: The command and git's message."""
        return f"git {self.command}: {self.message}"
