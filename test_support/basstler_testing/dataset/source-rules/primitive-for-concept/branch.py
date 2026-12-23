"""
The classes concepts have.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Branch:
    """
    A branch.
    """

    name: str
    """
    Its name, for which there is no class.
    """

    @classmethod
    def named(cls, branch: str) -> Branch:
        """
        Make one from the text.
        """
        return cls(branch)


@dataclass(frozen=True)
class Account:
    """
    Who owns a repository.
    """

    name: str
    """
    Its name.
    """


@dataclass(frozen=True)
class Checkout:
    """
    What is checked out.
    """

    branch: str  # violation
    """
    The branch.
    """

    tracked: Branch | None
    """
    A branch of the class for it.
    """
