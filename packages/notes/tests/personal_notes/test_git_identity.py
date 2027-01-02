"""
Tests for :mod:`basstler.personal_notes.git_identity`: which identity file on the notes
branch belongs to the account a session works as.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from http import HTTPStatus
from pathlib import PurePosixPath

import pytest

from basstler.git.environment import GitVariable
from basstler.git_configuration import GitConfigurationKey
from basstler.git_option import GitOption
from basstler.git_subcommand import GitSubcommand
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
from basstler.personal_notes.branch import NotesBranchWriter, NotesFileChanges
from basstler.personal_notes.git_identity import CommitAuthor, GitIdentityRecord
from basstler.git.commands import GitCommandRunner, TransientGitSetting
from basstler.git.personal_notes import PersonalNotesBranch
from basstler.locations import ProjectLocation

from basstler_testing.scratch_repository import (
    SCRATCH_IDENTITY,
    GitIdentity,
    IdentitySample,
    ScratchRepository,
)
from basstler_testing.unreachable_github import UnreachableGitHub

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


# %% whose identity a notes commit takes


@pytest.fixture
def shared_notes_clone(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    A fresh clone in a cloud container, where :data:`SHARED_NOTES` records its owner's
    identity alone.
    """
    notes_repository.record_git_identity(identity=IdentitySample.OWNER.value)
    notes_repository.serve_notes_remote_as(clone_url=SHARED_NOTES.clone_url)
    for name, value in notes_repository.leave_identity_to_the_computer().items():
        monkeypatch.setenv(name, value)
    assert notes_repository.latest_notes_commit() == (SCRATCH_IDENTITY,) * 2
    return notes_repository


def writer_in(
    *, repository: ScratchRepository, login: str | None = SHARED_NOTES.owner
) -> NotesBranchWriter:
    """
    :param repository: The clone.
    :param login: Whom GitHub says the session works as.
    :return: What saves the clone's notes.
    """
    return NotesBranchWriter(
        branch=PersonalNotesBranch.from_clone(git=repository.git, environment={}),
        client=AccountReadingClient(login=login),
    )


def save_a_note(*, writer: NotesBranchWriter) -> None:
    """
    Commit a note and push it.
    """
    writer.write(
        edit=NotesFileChanges(changes={PurePosixPath("a-note.md"): "- a note\n"}),
        message="Save a note",
    )


def test_an_owner_s_notes_commit_takes_their_identity(
    shared_notes_clone: ScratchRepository,
):
    """
    GitHub names the notes' owner, whose identity is the recorded one.
    """
    save_a_note(writer=writer_in(repository=shared_notes_clone))

    assert shared_notes_clone.latest_notes_commit() == (IdentitySample.OWNER.value,) * 2


def test_a_notes_commit_takes_nobody_s_identity_where_the_account_is_unknown(
    shared_notes_clone: ScratchRepository,
):
    """
    The session may be a colleague's, so git decides as for any commit.
    """
    save_a_note(writer=writer_in(repository=shared_notes_clone, login=None))

    assert (
        shared_notes_clone.latest_notes_commit() == (IdentitySample.COMPUTER.value,) * 2
    )


@pytest.mark.parametrize("body", [None, {}, {AccountField.LOGIN.value: None}])
def test_an_answer_without_a_login_leaves_the_account_unknown(
    shared_notes_clone: ScratchRepository, body: dict[str, None] | None
):
    """
    GitHub answered, and named nobody.
    """

    class NamelessAccountClient(AccountReadingClient):
        """
        Answers the account's read with *body*.
        """

        def attempt_get(self, *, path: str) -> GitHubResponse:
            return GitHubResponse(body=body)

    save_a_note(
        writer=replace(
            writer_in(repository=shared_notes_clone),
            client=NamelessAccountClient(login=None),
        )
    )

    assert (
        shared_notes_clone.latest_notes_commit() == (IdentitySample.COMPUTER.value,) * 2
    )


def test_an_unreachable_github_is_asked_once(
    shared_notes_clone: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    A save does not wait for GitHub to come back.
    """
    writer = NotesBranchWriter(branch=writer_in(repository=shared_notes_clone).branch)
    with UnreachableGitHub.serve() as github:
        for name, value in github.variables.items():
            monkeypatch.setenv(name, value)
        save_a_note(writer=writer)

    assert len(github.requested_addresses) == 1
    assert (
        shared_notes_clone.latest_notes_commit() == (IdentitySample.COMPUTER.value,) * 2
    )


# %% notes that came from another remote than the configured one


@pytest.fixture
def fork_clone(shared_notes_clone: ScratchRepository) -> ScratchRepository:
    """
    A colleague's clone of their own fork without notes, whose branch tracks
    :data:`SHARED_NOTES`.
    """
    shared_notes_clone.keep_notes_upstream_only(
        origin_url=Repository(owner=COLLEAGUE, name=SHARED_NOTES.name).clone_url,
        upstream_url=SHARED_NOTES.clone_url,
    )
    return shared_notes_clone


def test_owning_the_fork_gives_nobody_the_notes_owner_s_identity(
    fork_clone: ScratchRepository,
):
    """
    Whose the notes are is asked of the remote they came from.
    """
    save_a_note(writer=writer_in(repository=fork_clone, login=COLLEAGUE))

    assert fork_clone.latest_notes_commit() == (IdentitySample.COMPUTER.value,) * 2


def test_the_session_s_notes_repository_is_the_one_that_served_them(
    fork_clone: ScratchRepository,
):
    """
    A session start gives a colleague their own file, not the notes owner's.
    """
    branch = PersonalNotesBranch.from_clone(git=fork_clone.git, environment={})
    assert branch.fetch() != branch.location.remote

    record = GitIdentityRecord.from_session(
        project_root=fork_clone.project_root,
        environment={},
        client=AccountReadingClient(login=COLLEAGUE),
    )

    assert record == GitIdentityRecord(notes_repository=SHARED_NOTES, login=COLLEAGUE)


# %% an identity the person chose


def counted_settings(*, settings: dict[str, str]) -> dict[str, str]:
    """
    :param settings: Git settings by key.
    :return: The variables a person sets to give git those settings.
    """
    variables = {GitVariable.CONFIGURATION_COUNT.value: str(len(settings))}
    for index, (key, value) in enumerate(settings.items()):
        variables[f"{GitVariable.CONFIGURATION_KEY_PREFIX}{index}"] = key
        variables[f"{GitVariable.CONFIGURATION_VALUE_PREFIX}{index}"] = value
    return variables


def handed_down_settings(*, settings: dict[str, str]) -> dict[str, str]:
    """
    :param settings: Git settings by key.
    :return: The variables ``git -c`` gives those settings to what it starts with.
    """
    variables: dict[str, str] = {}
    for key, value in settings.items():
        variables |= TransientGitSetting(key=key, value=value).variables(
            environment=variables
        )
    return variables


@pytest.mark.parametrize("variables_of", [counted_settings, handed_down_settings])
def test_an_identity_set_for_the_command_wins(
    shared_notes_clone: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    variables_of: Callable[..., dict[str, str]],
):
    """
    A git setting given for one command is the person's choice, as the clone's is.
    """
    chosen = IdentitySample.CHOSEN.value
    settings = {
        GitConfigurationKey.USER_NAME.value: chosen.name,
        GitConfigurationKey.USER_EMAIL.value: chosen.email,
    }
    for name, value in variables_of(settings=settings).items():
        monkeypatch.setenv(name, value)

    save_a_note(writer=writer_in(repository=shared_notes_clone))

    assert shared_notes_clone.latest_notes_commit() == (chosen,) * 2


@pytest.mark.parametrize(
    ("key", "value"),
    [
        (GitConfigurationKey.USER_NAME, IdentitySample.CHOSEN.value.name),
        (GitConfigurationKey.USER_EMAIL, IdentitySample.CHOSEN.value.email),
    ],
)
def test_half_an_identity_in_the_clone_is_none(
    shared_notes_clone: ScratchRepository, key: GitConfigurationKey, value: str
):
    """
    A name without an address, or the other way round, names nobody to commit as.
    """
    shared_notes_clone.run_git(GitSubcommand.CONFIGURATION, GitOption.LOCAL, key, value)

    save_a_note(writer=writer_in(repository=shared_notes_clone))

    assert shared_notes_clone.latest_notes_commit() == (IdentitySample.OWNER.value,) * 2


# %% a recorded name git refuses


def test_a_save_goes_on_where_git_refuses_the_recorded_name(
    shared_notes_clone: ScratchRepository,
):
    """
    Git commits as nobody whose name has no character it keeps.
    """
    shared_notes_clone.record_git_identity(
        identity=GitIdentity(name="<>", email=IdentitySample.OWNER.value.email)
    )

    save_a_note(writer=writer_in(repository=shared_notes_clone))

    assert (
        shared_notes_clone.latest_notes_commit() == (IdentitySample.COMPUTER.value,) * 2
    )


# %% whose identity a colleague's commit takes


@pytest.mark.parametrize(
    ("is_their_own_recorded", "expected"),
    [(True, IdentitySample.COLLEAGUE), (False, IdentitySample.COMPUTER)],
)
def test_a_colleague_s_notes_commit_takes_only_their_own_identity(
    notes_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
    is_their_own_recorded: bool,
    expected: IdentitySample,
):
    """
    A colleague's commit is theirs, or whoever git names, but not another contributor's.
    """
    notes_repository.record_git_identity(identity=IdentitySample.OWNER.value)
    if is_their_own_recorded:
        notes_repository.record_git_identity(
            identity=IdentitySample.COLLEAGUE.value,
            path=GitIdentityRecord(notes_repository=SHARED_NOTES, login=COLLEAGUE).path,
        )
    notes_repository.serve_notes_remote_as(clone_url=SHARED_NOTES.clone_url)
    for name, value in notes_repository.leave_identity_to_the_computer().items():
        monkeypatch.setenv(name, value)
    assert notes_repository.latest_notes_commit() == (SCRATCH_IDENTITY,) * 2

    NotesBranchWriter(
        branch=PersonalNotesBranch.from_clone(
            git=GitCommandRunner(working_directory=notes_repository.project_root),
            environment={},
        ),
        client=AccountReadingClient(login=COLLEAGUE),
    ).write(
        edit=NotesFileChanges(changes={PurePosixPath("a-note.md"): "- a note\n"}),
        message="Save a note",
    )

    assert notes_repository.latest_notes_commit() == (expected.value,) * 2


def test_a_clone_with_its_own_identity_asks_github_nothing(
    notes_repository: ScratchRepository,
):
    """
    Whose session it is matters only where the recorded identity is needed.
    """
    notes_repository.serve_notes_remote_as(clone_url=SHARED_NOTES.clone_url)
    client = AccountReadingClient(login=COLLEAGUE)

    author = CommitAuthor.recorded_for_notes_commit(
        checkout=notes_repository.git, remote=SHARED_NOTES.clone_url, client=client
    )

    assert notes_repository.local_git_identity() == SCRATCH_IDENTITY
    assert author is None
    assert client.reads == []
