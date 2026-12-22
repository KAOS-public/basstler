"""
Tests for :mod:`basstler.github.repository_details`: what the repository resource says
the requesting account may do with the repository's contents.
"""

from __future__ import annotations

import pytest

from basstler.github.permission_level import PermissionLevel
from basstler.github.repository import Repository
from basstler.github.repository_details import RepositoryDetailsRead

REPOSITORY = Repository(owner="an-owner", name="a-project")
"""
The repository the resources in these tests are read from.
"""

REPOSITORY_RESOURCE = {"default_branch": "main", "fork": False, "private": False}
"""
The fields of a repository's resource every answer carries.
"""

# %% the account's access to the contents


@pytest.mark.parametrize(
    ("role", "access"),
    [
        ({"admin": False, "push": True, "pull": True}, PermissionLevel.WRITE),
        ({"admin": False, "push": False, "pull": True}, PermissionLevel.READ),
        ({"admin": False, "push": False, "pull": False}, None),
    ],
    ids=["may push", "may only read", "may do neither"],
)
def test_the_account_s_role_is_read_as_its_access_to_the_contents(
    role: dict[str, bool], access: PermissionLevel | None
):
    """
    The account s role is read as its access to the contents.
    """
    details = RepositoryDetailsRead(repository=REPOSITORY).parse(
        body={**REPOSITORY_RESOURCE, "permissions": role}
    )

    assert details.account_role.contents_access is access


def test_an_anonymous_answer_grants_no_access():
    """
    An anonymous answer grants no access.
    """
    assert (
        RepositoryDetailsRead(repository=REPOSITORY)
        .parse(body=REPOSITORY_RESOURCE)
        .account_role.contents_access
        is None
    )


@pytest.mark.parametrize(
    ("role", "is_admin"),
    [
        ({"admin": True, "push": True, "pull": True}, True),
        ({"admin": False, "push": True, "pull": True}, False),
    ],
    ids=["administers", "may only push"],
)
def test_the_account_s_role_says_whether_it_administers_the_repository(
    role: dict[str, bool], is_admin: bool
):
    """
    The account's role says whether it administers the repository.
    """
    details = RepositoryDetailsRead(repository=REPOSITORY).parse(
        body={**REPOSITORY_RESOURCE, "permissions": role}
    )

    assert details.account_role.is_admin is is_admin


def test_an_anonymous_answer_does_not_administer():
    """
    An anonymous answer does not administer.
    """
    assert (
        RepositoryDetailsRead(repository=REPOSITORY)
        .parse(body=REPOSITORY_RESOURCE)
        .account_role.is_admin
        is False
    )
