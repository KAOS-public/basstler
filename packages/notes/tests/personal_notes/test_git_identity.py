"""
Tests for :mod:`basstler.personal_notes.git_identity`: which identity file on the notes
branch belongs to the account a session works as.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from http import HTTPStatus
from pathlib import PurePosixPath

import pytest

from basstler.github.client import (
    GitHubAttemptClient,
    GitHubPath,
    GitHubResponse,
    GitHubWrite,
    HttpMethod,
)
from basstler.github.credential import CredentialProvider
from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.pull_request_record import AccountField
from basstler.github.repository import Repository
from basstler.personal_notes.locations import PersonalNotesProjectLocation
from basstler.personal_notes.git_identity import GitIdentityRecord
from basstler.locations import ProjectLocation

from basstler_testing.scratch_repository import ScratchRepository

SHARED_NOTES = Repository.parse(text="an-owner/a-team-project")
"""
A notes repository its owner shares with colleagues.
"""

COLLEAGUE = "a-colleague"
"""
The login of someone who shares :data:`SHARED_NOTES` without owning it.
"""

# %% a GitHub answering from memory


@dataclass(kw_only=True)
class AccountReadingClient(GitHubAttemptClient):
    """
    Answers the authenticated account's read with :attr:`login`, or refuses it when that
    is ``None``, recording what was read.
    """

    login: str | None
    """
    The login GitHub answers with, ``None`` to refuse the read.
    """

    reads: list[str] = field(default_factory=list)
    """
    Every path read, oldest first.
    """

    def attempt_get(self, *, path: str) -> GitHubResponse:
        self.reads.append(path)
        if self.login is not None:
            return GitHubResponse(body={AccountField.LOGIN.value: self.login})
        return GitHubResponse(
            body=None,
            failure=GitHubRequestFailed(
                status=HTTPStatus.UNAUTHORIZED,
                detail="",
                method=HttpMethod.GET,
                path=path,
                credential_origin=CredentialProvider.CALLER,
            ),
        )

    def attempt_send(self, *, write: GitHubWrite) -> GitHubResponse:
        raise AssertionError(f"the identity lookup sent a write: {write}")


# %% whose file applies


def test_the_owner_keeps_the_identity_file_it_always_had():
    """
    The owner keeps the identity file it always had.
    """
    record = GitIdentityRecord(notes_repository=SHARED_NOTES, login=SHARED_NOTES.owner)

    assert record.path == PurePosixPath(ProjectLocation.GIT_IDENTITY)


def test_the_owner_is_recognized_whatever_the_case_of_the_login():
    """
    The owner is recognized whatever the case of the login.
    """
    record = GitIdentityRecord(
        notes_repository=SHARED_NOTES, login=SHARED_NOTES.owner.upper()
    )

    assert record.is_owner


def test_a_colleague_gets_a_file_named_after_their_login():
    """
    A colleague gets a file named after their login.
    """
    record = GitIdentityRecord(notes_repository=SHARED_NOTES, login=COLLEAGUE)

    assert record.path == (
        PurePosixPath(PersonalNotesProjectLocation.CONTRIBUTOR_GIT_IDENTITIES)
        / COLLEAGUE
    )


def test_an_unknown_login_falls_back_to_the_owner_s_file():
    """
    An unknown login falls back to the owner s file.
    """
    record = GitIdentityRecord(notes_repository=SHARED_NOTES, login=None)

    assert record.path == PurePosixPath(ProjectLocation.GIT_IDENTITY)


def test_a_notes_remote_naming_no_repository_falls_back_to_the_owner_s_file():
    """
    A notes remote naming no repository falls back to the owner s file.
    """
    record = GitIdentityRecord(notes_repository=None, login=COLLEAGUE)

    assert record.path == PurePosixPath(ProjectLocation.GIT_IDENTITY)


# %% whether the owner is confirmed


@pytest.mark.parametrize(
    ("record", "is_confirmed_owner"),
    [
        (
            GitIdentityRecord(
                notes_repository=SHARED_NOTES, login=SHARED_NOTES.owner.upper()
            ),
            True,
        ),
        (GitIdentityRecord(notes_repository=SHARED_NOTES, login=COLLEAGUE), False),
        (GitIdentityRecord(notes_repository=SHARED_NOTES, login=None), False),
        (GitIdentityRecord(notes_repository=None, login=SHARED_NOTES.owner), False),
    ],
    ids=["the owner", "a colleague", "an unknown login", "notes off GitHub"],
)
def test_only_a_known_owner_is_confirmed(
    record: GitIdentityRecord, is_confirmed_owner: bool
):
    """
    The owner is confirmed only when GitHub names the owner's account, never when either
    side is unknown.
    """
    assert record.is_confirmed_owner is is_confirmed_owner


# %% reading the session


def test_the_session_s_login_and_notes_repository_are_read(
    scratch_repository: ScratchRepository,
):
    """
    A session's record holds its GitHub login and the repository its notes are on.
    """
    scratch_repository.serve_notes_remote_as(clone_url=SHARED_NOTES.clone_url)
    client = AccountReadingClient(login=COLLEAGUE)

    record = GitIdentityRecord.from_session(
        project_root=scratch_repository.project_root, environment={}, client=client
    )

    assert record == GitIdentityRecord(notes_repository=SHARED_NOTES, login=COLLEAGUE)
    assert client.reads == [str(GitHubPath.AUTHENTICATED_USER)]


def test_github_is_not_asked_whose_session_it_is_for_notes_off_github(
    scratch_repository: ScratchRepository,
):
    """
    A notes remote naming no GitHub repository leaves no owner to compare a login with,
    so GitHub is never asked for one.
    """
    client = AccountReadingClient(login=COLLEAGUE)

    record = GitIdentityRecord.from_session(
        project_root=scratch_repository.project_root, environment={}, client=client
    )

    assert record == GitIdentityRecord(notes_repository=None, login=None)
    assert client.reads == []


def test_a_refused_account_read_leaves_the_login_unknown(
    scratch_repository: ScratchRepository,
):
    """
    A refused account read leaves the login unknown.
    """
    scratch_repository.serve_notes_remote_as(clone_url=SHARED_NOTES.clone_url)

    record = GitIdentityRecord.from_session(
        project_root=scratch_repository.project_root,
        environment={},
        client=AccountReadingClient(login=None),
    )

    assert record.login is None
