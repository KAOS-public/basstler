"""
A GitHub account, as issues and pull requests name the people on them.
"""

from __future__ import annotations

from basstler.account import Account
from basstler.json_model import ValidatedJSONModel

# %% an account as GitHub returns it


class GitHubAccount(Account, ValidatedJSONModel):
    """
    One GitHub account.
    """

    def is_same_account(self, *, other: GitHubAccount) -> bool:
        """
        :param other: Another account.
        :return: Whether it is this account, whose login GitHub reads in any letter case.
        """
        return self.login.casefold() == other.login.casefold()
