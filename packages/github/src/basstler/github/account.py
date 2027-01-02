"""
A GitHub account, as issues and pull requests name the people on them.
"""

from __future__ import annotations

from dataclasses import field
from typing import Annotated, Literal

from pydantic import Field

from basstler.account import Account
from basstler.json_model import ValidatedJSONModel

# %% an account as GitHub returns it


class GitHubAccount(Account, ValidatedJSONModel):
    """
    One GitHub account, told from others by its login.
    """

    account_id: Annotated[int | None, Field(alias="id")] = field(
        default=None, compare=False
    )
    """
    The number GitHub keeps for the account when its login changes, ``None`` when what
    names the account does not say.
    """

    @property
    def api_path(self) -> str:
        """
        The REST path GitHub describes the account at.
        """
        return f"/users/{self.login}"

    def is_same_account(self, *, other: GitHubAccount) -> bool:
        """
        :param other: Another account.
        :return: Whether it is this account, whose login GitHub reads in any letter case.
        """
        return self.login.casefold() == other.login.casefold()


class PersonalGitHubAccountProfile(GitHubAccount):
    """
    What GitHub describes one person's account as; an organization's does not parse.
    """

    kind: Annotated[Literal["User"], Field(alias="type")] = field(kw_only=True)
    """
    Who is behind the account.
    """
