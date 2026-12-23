"""
Tests for github/account.py: telling whether two GitHub accounts are the same one.
"""

from __future__ import annotations

import pytest

from basstler.github.account import GitHubAccount
from basstler.github.issue import AuthoredIssue

# %% the same account


@pytest.mark.parametrize(
    ("login", "is_same"),
    [
        ("the-owner", True),
        ("THE-OWNER", True),
        ("The-Owner", True),
        ("another-reviewer", False),
    ],
)
def test_an_account_is_the_same_one_in_any_letter_case(login, is_same):
    """
    An account is the same one in any letter case.
    """
    assert (
        GitHubAccount(login="the-owner").is_same_account(
            other=GitHubAccount(login=login)
        )
        is is_same
    )


# %% an account that no longer exists


def test_an_issue_of_deleted_accounts_names_the_unknown_login():
    """
    GitHub answers null for a deleted account, whether it opened the issue or is
    assigned to it.
    """
    issue = AuthoredIssue.from_json(
        data={
            "number": 7,
            "html_url": "https://github.com/the-owner/the-repository/issues/7",
            "title": "An issue whose people are gone",
            "user": None,
            "assignees": [None],
        }
    )

    unknown = GitHubAccount(login=GitHubAccount.unknown_login)
    assert issue.author == unknown
    assert issue.assignees == (unknown,)
