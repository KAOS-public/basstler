"""
The things a hosting service keeps.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class Author:
    """
    Who wrote something.
    """

    login: str
    """
    The name they sign in with.
    """


@dataclass(frozen=True, kw_only=True)
class Repository:
    """
    A project and its history.
    """

    owner: str
    """
    The account it belongs to.
    """

    short_name: str
    """
    What it is called under that account.
    """


@dataclass(frozen=True, kw_only=True)
class Commit:
    """
    A saved state of a repository.
    """

    identifier: str
    """
    Its 40 hexadecimal digits.
    """


@dataclass(frozen=True, kw_only=True)
class Branch:
    """
    A line of commits.
    """

    repository: Repository
    """
    The repository it is in.
    """

    short_name: str
    """
    What it is called there.
    """


@dataclass(frozen=True, kw_only=True)
class Label:
    """
    A mark put on an issue.
    """

    text: str
    """
    What it says.
    """


@dataclass(frozen=True, kw_only=True)
class Milestone:
    """
    A date issues are due by.
    """

    title: str
    """
    What it is called.
    """
