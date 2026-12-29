"""
Test the setup checks of the session's access to the notes and its git identity.
"""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandFailed
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.github.client import GitHubPath, GitHubRestClient
from basstler.github.pull_request_record import AccountField
from basstler.github.repository import Repository
from basstler.locations import ClaudeCodeVariable, ProjectLocation
from basstler.personal_notes.access import NotesRepositoryAccess
from basstler.personal_notes.git_identity import GitIdentityRecord
from basstler.setup.environment import GitAuthorVariable
from basstler.setup.report import CheckResult, CheckStatus
from basstler.setup.session_checks import GitIdentityCheck, NotesRepositoryAccessCheck
from basstler.setup.session_start_steps import SetupVerdict
from basstler.shell_configuration import FetchedBranchReference

from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.github.path_answering_client import PathAnsweringClient
from basstler_testing.lost_git_object import lose_file
from basstler_testing.scratch_repository import (
    SCRATCH_IDENTITY,
    GitIdentity,
    ScratchRepository,
    initialize_bare_repository,
)

from basstler_testing.inspected_clone import clone_of

SEPARATE_NOTES = Repository.parse(text="an-owner/a-project-notes")
"""
A GitHub repository keeping the notes of another one.
"""

COLLEAGUE = "a-colleague"
"""
The login of somebody else than :data:`SEPARATE_NOTES`' owner.
"""

COLLEAGUE_IDENTITY = GitIdentity(name="Grace Hopper", email="grace@example.com")
"""
Who the colleague's commits are authored by.
"""

SHOWN_IDENTITY = f"{SCRATCH_IDENTITY.name} <{SCRATCH_IDENTITY.email}>"
"""
The scratch identity as a row shows it.
"""


@pytest.fixture(autouse=True)
def only_the_clone_s_own_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Leave no identity in the environment or the user's configuration.
    """
    for variable in GitAuthorVariable:
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)


@pytest.fixture
def recorded_repository(notes_repository: ScratchRepository) -> ScratchRepository:
    """
    :return: A repository whose notes record the identity it commits as.
    """
    notes_repository.update_notes_branch_file(
        relative_path=ProjectLocation.GIT_IDENTITY,
        content=SCRATCH_IDENTITY.to_git_config_file(),
    )
    return notes_repository


# %% the access to the notes


@pytest.mark.parametrize(
    ("in_cloud_session", "status"),
    [("true", CheckStatus.NEEDS_SETUP), ("", CheckStatus.OK)],
)
def test_only_a_cloud_session_has_to_attach_a_separate_notes_repository(
    in_cloud_session: str,
    status: CheckStatus,
    notes_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    Elsewhere git's own credential reaches it, or the fetch says why not.
    """
    monkeypatch.setenv(ClaudeCodeVariable.REMOTE, in_cloud_session)
    notes_repository.run_git(
        GitSubcommand.CONFIGURATION,
        "claude.personalNotesRemote",
        SEPARATE_NOTES.clone_url,
    )
    client = PathAnsweringClient(forbidden={SEPARATE_NOTES.api_path})

    result = NotesRepositoryAccessCheck(client=client).result(
        clone=clone_of(notes_repository)
    )

    assert result.status is status


def test_a_missing_access_is_said_with_the_way_to_get_it(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    The session is told to run the setup checks again.
    """
    monkeypatch.setenv(ClaudeCodeVariable.REMOTE, "true")
    notes_repository.run_git(
        GitSubcommand.CONFIGURATION,
        "claude.personalNotesRemote",
        SEPARATE_NOTES.clone_url,
    )
    client = PathAnsweringClient(forbidden={SEPARATE_NOTES.api_path})

    result = NotesRepositoryAccessCheck(client=client).result(
        clone=clone_of(notes_repository)
    )

    assert result.detail == NotesRepositoryAccess(
        notes_repository=SEPARATE_NOTES, checkout_repository=None
    ).missing_access(client=client, retry_command=SetupVerdict.retry_command)


def test_a_cloud_session_reaching_the_notes_passes(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    The repository answers the session's credential.
    """
    monkeypatch.setenv(ClaudeCodeVariable.REMOTE, "true")
    notes_repository.run_git(
        GitSubcommand.CONFIGURATION,
        "claude.personalNotesRemote",
        SEPARATE_NOTES.clone_url,
    )

    result = NotesRepositoryAccessCheck(
        client=PathAnsweringClient(answers={SEPARATE_NOTES.api_path: {}})
    ).result(clone=clone_of(notes_repository))

    assert result.status is CheckStatus.OK


# %% the git identity


def test_the_recorded_identity_passes(recorded_repository: ScratchRepository):
    """
    The row names it, and where it is recorded.
    """
    result = GitIdentityCheck(client=PathAnsweringClient()).result(
        clone=clone_of(recorded_repository)
    )

    assert result == CheckResult(
        status=CheckStatus.OK,
        detail=f"commits here are authored as {SHOWN_IDENTITY}, matching "
        f"'{ProjectLocation.GIT_IDENTITY.as_posix()}' on "
        f"'{ScratchBranch.PERSONAL_NOTES}'",
    )


def test_a_session_without_a_credential_is_compared_with_the_owner_s_identity(
    recorded_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    Whose session it is stays unknown, so the notes' first identity file applies.
    """
    monkeypatch.setattr(GitHubRestClient, "found_credential", None)
    recorded_repository.resolve_notes_remote_to()
    recorded_repository.run_git(
        GitSubcommand.CONFIGURATION,
        "claude.personalNotesRemote",
        SEPARATE_NOTES.clone_url,
    )
    recorded_repository.serve_notes_remote_as(clone_url=SEPARATE_NOTES.clone_url)

    result = GitIdentityCheck().result(clone=clone_of(recorded_repository))

    assert result.status is CheckStatus.OK
    assert f"'{ProjectLocation.GIT_IDENTITY.as_posix()}'" in result.detail


def test_a_colleague_s_own_identity_is_the_one_compared(
    recorded_repository: ScratchRepository,
):
    """
    Whoever shares the owner's notes commits as themselves.
    """
    record = GitIdentityRecord(notes_repository=SEPARATE_NOTES, login=COLLEAGUE)
    recorded_repository.update_notes_branch_file(
        relative_path=record.path, content=COLLEAGUE_IDENTITY.to_git_config_file()
    )
    recorded_repository.run_git(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_NAME,
        COLLEAGUE_IDENTITY.name,
    )
    recorded_repository.run_git(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_EMAIL,
        COLLEAGUE_IDENTITY.email,
    )
    recorded_repository.resolve_notes_remote_to()
    recorded_repository.run_git(
        GitSubcommand.CONFIGURATION,
        "claude.personalNotesRemote",
        SEPARATE_NOTES.clone_url,
    )
    recorded_repository.serve_notes_remote_as(clone_url=SEPARATE_NOTES.clone_url)
    client = PathAnsweringClient(
        answers={str(GitHubPath.AUTHENTICATED_USER): {AccountField.LOGIN: COLLEAGUE}}
    )

    result = GitIdentityCheck(client=client).result(clone=clone_of(recorded_repository))

    assert result.status is CheckStatus.OK
    assert f"'{record.path}'" in result.detail


@pytest.mark.parametrize("recorded", [None, "[user]\n\tname = Scratch Repo\n"])
def test_notes_recording_no_whole_identity_need_setup(
    recorded: str | None, notes_repository: ScratchRepository
):
    """
    The row says who commits are authored by meanwhile.
    """
    if recorded is not None:
        notes_repository.update_notes_branch_file(
            relative_path=ProjectLocation.GIT_IDENTITY, content=recorded
        )

    result = GitIdentityCheck(client=PathAnsweringClient()).result(
        clone=clone_of(notes_repository)
    )

    assert result.status is CheckStatus.NEEDS_SETUP
    assert result.detail.startswith(
        f"no complete '{ProjectLocation.GIT_IDENTITY.as_posix()}' on "
        f"'{ScratchBranch.PERSONAL_NOTES}' - commits here are authored as "
        f"{SHOWN_IDENTITY},"
    )


def test_an_identity_set_in_the_environment_outranks_the_clone_s(
    recorded_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    The row says where to look, which no git configuration shows.
    """
    monkeypatch.setenv(GitAuthorVariable.NAME, COLLEAGUE_IDENTITY.name)
    monkeypatch.setenv(GitAuthorVariable.EMAIL, COLLEAGUE_IDENTITY.email)

    result = GitIdentityCheck(client=PathAnsweringClient()).result(
        clone=clone_of(recorded_repository)
    )

    assert result == CheckResult(
        status=CheckStatus.NEEDS_SETUP,
        detail=f"'{ProjectLocation.GIT_IDENTITY.as_posix()}' records {SHOWN_IDENTITY}, "
        f"but commits here are authored as {COLLEAGUE_IDENTITY.name} "
        f"<{COLLEAGUE_IDENTITY.email}> - {GitIdentityCheck.precedence_note}",
    )
    assert GitAuthorVariable.NAME in result.detail


@pytest.mark.parametrize(
    ("variable", "value", "in_force"),
    [
        (
            GitAuthorVariable.NAME,
            COLLEAGUE_IDENTITY.name,
            replace(SCRATCH_IDENTITY, name=COLLEAGUE_IDENTITY.name),
        ),
        (
            GitAuthorVariable.EMAIL,
            COLLEAGUE_IDENTITY.email,
            replace(SCRATCH_IDENTITY, email=COLLEAGUE_IDENTITY.email),
        ),
    ],
)
def test_one_variable_alone_is_named_as_what_sets_the_identity(
    variable: GitAuthorVariable,
    value: str,
    in_force: GitIdentity,
    recorded_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    Git takes the other half from the configuration, which is right.
    """
    monkeypatch.setenv(variable, value)

    result = GitIdentityCheck(client=PathAnsweringClient()).result(
        clone=clone_of(recorded_repository)
    )

    assert result.status is CheckStatus.NEEDS_SETUP
    assert f"authored as {in_force.name} <{in_force.email}>" in result.detail
    assert result.detail.endswith("outranks every git config file")


@pytest.mark.parametrize(
    "in_force",
    [
        pytest.param(
            replace(SCRATCH_IDENTITY, email=COLLEAGUE_IDENTITY.email),
            id="other email",
        ),
        pytest.param(
            replace(SCRATCH_IDENTITY, name=COLLEAGUE_IDENTITY.name),
            id="other name",
        ),
        pytest.param(
            replace(SCRATCH_IDENTITY, email="nobody"),
            id="no email address",
        ),
    ],
)
def test_an_identity_differing_in_one_half_names_both_identities(
    in_force: GitIdentity, recorded_repository: ScratchRepository
):
    """
    Either half says somebody else made the commit.
    """
    recorded_repository.run_git(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, in_force.name
    )
    recorded_repository.run_git(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_EMAIL, in_force.email
    )

    result = GitIdentityCheck(client=PathAnsweringClient()).result(
        clone=clone_of(recorded_repository)
    )

    assert result.status is CheckStatus.NEEDS_SETUP
    assert (
        f"records {SHOWN_IDENTITY}, but commits here are authored as "
        f"{in_force.name} <{in_force.email}> - "
    ) in result.detail


def test_an_address_that_is_no_email_address_passes_where_it_is_the_recorded_one(
    notes_repository: ScratchRepository,
):
    """
    Git authors commits with whatever text it is given.
    """
    identity = replace(SCRATCH_IDENTITY, email="nobody")
    notes_repository.update_notes_branch_file(
        relative_path=ProjectLocation.GIT_IDENTITY,
        content=identity.to_git_config_file(),
    )
    notes_repository.run_git(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_EMAIL, identity.email
    )

    result = GitIdentityCheck(client=PathAnsweringClient()).result(
        clone=clone_of(notes_repository)
    )

    assert result.status is CheckStatus.OK
    assert f"authored as {identity.name} <{identity.email}>," in result.detail


def test_an_identity_only_the_clone_s_configuration_sets_is_looked_for_there(
    recorded_repository: ScratchRepository,
):
    """
    No variable is named where none is set.
    """
    recorded_repository.run_git(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_NAME,
        COLLEAGUE_IDENTITY.name,
    )

    result = GitIdentityCheck(client=PathAnsweringClient()).result(
        clone=clone_of(recorded_repository)
    )

    assert result.status is CheckStatus.NEEDS_SETUP
    assert result.detail.endswith("in git config --local and --global")


def test_a_clone_without_any_identity_needs_setup(
    recorded_repository: ScratchRepository,
):
    """
    A commit there fails.
    """
    recorded_repository.clear_local_git_identity()
    recorded_repository.run_git(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_EXPLICIT, "true"
    )

    result = GitIdentityCheck(client=PathAnsweringClient()).result(
        clone=clone_of(recorded_repository)
    )

    assert result.status is CheckStatus.NEEDS_SETUP
    assert result.detail.startswith("git cannot determine an author identity")


def test_notes_without_a_branch_record_no_identity(
    recorded_repository: ScratchRepository, tmp_path: Path
):
    """
    There is nowhere to look.
    """
    recorded_repository.resolve_notes_remote_to(
        remote=initialize_bare_repository(tmp_path / "empty.git")
    )

    result = GitIdentityCheck(client=PathAnsweringClient()).result(
        clone=clone_of(recorded_repository)
    )

    assert result == CheckResult(
        status=CheckStatus.NEEDS_SETUP,
        detail="not checked - the branch that would record it doesn't exist yet",
    )


def test_an_identity_file_git_cannot_parse_is_not_said_to_be_incomplete(
    recorded_repository: ScratchRepository,
):
    """
    The name is there, before the line that breaks the file.
    """
    recorded_repository.update_notes_branch_file(
        relative_path=ProjectLocation.GIT_IDENTITY,
        content=f"{SCRATCH_IDENTITY.to_git_config_file()}[broken\n",
    )

    with pytest.raises(GitCommandFailed):
        GitIdentityCheck(client=PathAnsweringClient()).result(
            clone=clone_of(recorded_repository)
        )


def test_an_identity_file_the_clone_lost_is_not_said_to_be_missing(
    recorded_repository: ScratchRepository,
):
    """
    The notes list the file, and its text is gone.
    """
    clone = clone_of(recorded_repository)
    clone.fetched_notes()
    lose_file(
        git=recorded_repository.git,
        revision=UnresolvedRevision(expression=FetchedBranchReference.PERSONAL_NOTES),
        path=ProjectLocation.GIT_IDENTITY.value,
    )

    with pytest.raises(GitCommandFailed):
        GitIdentityCheck(client=PathAnsweringClient()).result(clone=clone)
