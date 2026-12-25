"""
Values that are plain text though their name promises an object.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from pydantic import Field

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
