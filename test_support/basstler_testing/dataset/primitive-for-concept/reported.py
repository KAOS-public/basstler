"""
Values that are plain text though their name promises an object.
"""

from __future__ import annotations

from dataclasses import InitVar, dataclass
from functools import cached_property
from typing import Annotated, Final

from pydantic import Field

from basstler.class_property import classproperty
from basstler.git.branch import Branch
from basstler.json_model import ValidatedJSONModel


@dataclass(frozen=True)
class Checkout:
    """
    What is checked out.
    """

    branch: str  # violation
    """
    The branch.
    """

    repository: str | None  # violation
    """
    Where it is.
    """

    @property
    def commit(self) -> None | str:  # violation
        """
        What it is at.
        """
        return None


class Head(ValidatedJSONModel):
    """
    A payload whose key is not the field's name.
    """

    commit: Annotated[str, Field(alias="sha")]  # violation
    """
    The key is ``sha``, so the field's name is this module's own.
    """


def delete(
    account: Annotated[str, "login"],  # violation
) -> None:
    """
    Delete it.
    """
    print(account)


def announce(branch: str) -> None:  # violation
    """
    Asking what kind of thing it is does not make a branch of it.
    """
    print(isinstance(branch, str))


class Stored:
    """
    Declares its values in other ways.
    """

    commit: InitVar[str]  # violation
    """
    Given to the initializer.
    """

    account: Final = ""  # violation
    """
    Text by what it is given.
    """

    def __init__(self, text: str) -> None:
        self.account: str = text  # violation

    @cached_property
    def branch(self) -> str:  # violation
        """
        Read once.
        """
        return ""

    @classproperty
    def repository(cls) -> str:  # violation
        """
        Read on the class.
        """
        return ""


class Named:
    """
    Has a method named as a concept.
    """

    def branch(self) -> None:
        """
        Do nothing.
        """


class Renamed(Named):
    """
    Declares a field over the method.
    """

    branch: str = ""  # violation
    """
    The branch.
    """


def switch(
    commit: Final[str],  # violation
) -> None:
    """
    Take it.
    """
    print(commit)


def log(branch: str) -> None:  # violation
    """
    Handing text to a method of the class makes no branch of it.
    """
    Branch.log(branch)
