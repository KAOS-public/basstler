"""
A GitHub account, as issues and pull requests name the people on them.
"""

from __future__ import annotations

from basstler.account import Account
from basstler.json_model import ValidatedJSONModel

# %% the accounts of apps

APP_LOGIN_ENDING = "[bot]"
"""
What the login of every GitHub app ends with.
"""

COPILOT_LOGIN = "Copilot"
"""
The login of GitHub's own reviewer, the one app without :data:`APP_LOGIN_ENDING`.
"""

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

    @property
    def is_app(self) -> bool:
        """
        Whether a GitHub app acts under it, not a person.
        """
        return self.login.endswith(APP_LOGIN_ENDING) or self.is_same_account(
            other=GitHubAccount(login=COPILOT_LOGIN)
        )
