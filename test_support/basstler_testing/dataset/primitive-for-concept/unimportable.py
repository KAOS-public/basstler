"""
A module Python cannot import, so what a base class declares is unknown.
"""

from __future__ import annotations

from typing import override

from nowhere import Missing, Repository


class Reader(Missing):
    """
    Has a base that nothing can look up.
    """

    repository: str
    """
    Perhaps declared by the base.
    """

    def read(self, branch: str) -> None:
        """
        Perhaps chosen by the base.
        """
        print(branch)


class Writer:
    """
    Has no base, but overrides what Python gives every object.
    """

    @override
    def write(self, branch: str) -> None:
        print(branch)


def delete(branch: str) -> None:  # violation
    """
    Has no class at all.
    """
    print(branch)


def show(repository: str) -> None:  # violation
    """
    Another module's class of the same name.
    """
    print(Repository(repository))
