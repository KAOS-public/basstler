"""
Tests for basstler.recommender.owner_identity: whose commits count as the owner's.
"""

from __future__ import annotations

import pytest

from basstler.github.account import GitHubAccount
from basstler.github.rest_models import CommitAuthor
from basstler.recommender.owner_identity import MergeCredit, OwnerIdentity


@pytest.mark.parametrize(
    ("owner", "expected"),
    [
        (OwnerIdentity(), False),
        (OwnerIdentity(commit_emails=("someone@example.com",)), True),
        (OwnerIdentity(commit_names=("Someone",)), True),
    ],
)
def test_an_owner_is_known_by_an_address_or_a_name(
    owner: OwnerIdentity, expected: bool
):
    """
    Either one is enough to find their commits.
    """
    assert owner.is_known is expected


# %% whose merge it is

OWN_COMMIT = CommitAuthor(name="Some One", email="me@example.com")
"""
What git says of a commit the owner wrote.
"""

SESSION_COMMIT = CommitAuthor(name="Helper", email="helper@example.com")
"""
What git says of a commit an assistant wrote in a session.
"""

COLLEAGUE_COMMIT = CommitAuthor(name="Colleague", email="colleague@example.com")
"""
What git says of a commit of somebody else.
"""

OWNER = OwnerIdentity(
    accounts=("someone",),
    commit_emails=("Me@example.com",),
    session_names=("helper",),
)
"""
An owner with an account.
"""


@pytest.mark.parametrize(
    ("opener_login", "authors", "expected"),
    [
        ("SomeOne", (OWN_COMMIT, SESSION_COMMIT), MergeCredit.OWN_COMMIT),
        ("SomeOne", (COLLEAGUE_COMMIT, SESSION_COMMIT), MergeCredit.SESSION_COMMITS),
        ("SomeOne", (COLLEAGUE_COMMIT,), MergeCredit.SOMEBODY_ELSE),
        ("colleague", (OWN_COMMIT,), MergeCredit.SOMEBODY_ELSE),
        ("colleague", (SESSION_COMMIT,), MergeCredit.SOMEBODY_ELSE),
        (None, (OWN_COMMIT,), MergeCredit.OWN_COMMIT),
        (None, (SESSION_COMMIT,), MergeCredit.SOMEBODY_ELSE),
    ],
)
def test_a_merge_is_theirs_who_opened_it_and_wrote_or_had_it_written(
    opener_login: str | None,
    authors: tuple[CommitAuthor, ...],
    expected: MergeCredit,
):
    """
    Where nobody says who opened it, a commit of an assistant could be anyone's.
    """
    opener = None if opener_login is None else GitHubAccount(login=opener_login)

    assert OWNER.credit_of(opener=opener, authors=authors) is expected


def test_the_name_of_an_assistant_is_never_the_owners():
    """
    Listed with the owner's names by mistake, its address still tells it.
    """
    owner = OwnerIdentity(
        commit_names=(SESSION_COMMIT.name,), session_emails=(SESSION_COMMIT.email,)
    )

    assert not owner.wrote(author=SESSION_COMMIT)
    assert owner.wrote_in_session(author=SESSION_COMMIT)
