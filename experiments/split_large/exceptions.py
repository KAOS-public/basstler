"""
What can be wrong with how a row is asked for.
"""

from __future__ import annotations

from dataclasses import dataclass

from krrood.exceptions import DataclassException


@dataclass
class UndescribedPullRequestBelow(DataclassException):
    """
    Raised when a row stands on an open pull request its description does not have.
    """

    commit: str
    """
    The pull request's commit.
    """

    def error_message(self) -> str:
        return (
            f"The row stands on {self.commit}, which the description has no part for."
        )

    def suggest_correction(self) -> str:
        return "Describe it in a [below] table, or leave the commit out."
