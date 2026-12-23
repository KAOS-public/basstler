"""
A GitHub account, as issues and pull requests name the people on them.
"""

from __future__ import annotations

from typing import Any

from krrood.patterns.called_positionally import called_positionally
from pydantic import model_validator

from basstler.account import Account
from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel

# %% an account as GitHub returns it


class GitHubAccount(Account, ValidatedJSONModel):
    """
    One GitHub account, whose login is a placeholder once the account is gone.
    """

    @classproperty
    def unknown_login(cls) -> str:
        """
        Stands in for the login of an account that no longer exists.
        """
        return "(unknown)"

    @called_positionally
    @model_validator(mode="before")
    @classmethod
    def read_deleted_account(cls, data: Any) -> Any:
        """
        :param data: The account's object, which GitHub reports as null for a deleted
            account.
        :return: The object, with :attr:`unknown_login` standing in for a deleted one.
        """
        if data is None:
            return {"login": cls.unknown_login}
        return data

    def is_same_account(self, *, other: GitHubAccount) -> bool:
        """
        :param other: Another account.
        :return: Whether it is this account, whose login GitHub reads in any letter case.
        """
        return self.login.casefold() == other.login.casefold()
