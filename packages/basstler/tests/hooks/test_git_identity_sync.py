"""
Integration tests for the git identity round trip between a clone and the personal-notes
branch: session-start.sh filling a clone's missing identity, and save-git-identity.sh
recording one.

A local bare repository stands in for the personal-notes remote.
"""

from __future__ import annotations

import subprocess
from pathlib import PurePath

import pytest

from basstler.git_option import GitOption
from basstler.git_subcommand import RemoteSubcommand
from basstler.github.repository import Repository
from basstler.locations import PluginLocation, ProjectLocation
from basstler.personal_notes.locations import PersonalNotesProjectLocation
from basstler.setup.locations import SetupPluginLocation
from basstler.personal_notes import git_identity
from basstler.shell_configuration import ShellConfigurationFunction
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.hooks.session_start_summary import (
    SummaryLine,
    SummaryMessage,
    summary_message,
    summary_value,
)
from basstler_testing.scratch_repository import (
    SCRATCH_IDENTITY,
    GitIdentity,
    ScratchRepository,
)
from basstler_testing.unreachable_github import UnreachableGitHub

RECORDED_IDENTITY = GitIdentity(name="Ada Lovelace", email="ada@example.com")
"""
The identity the notes branch carries in these tests, deliberately different from
:data:`SCRATCH_IDENTITY` so the two can never be confused for one another.
"""

IDENTITY_FILE_WITHOUT_EMAIL = f"[user]\n\tname = {RECORDED_IDENTITY.name}\n"
"""
A recording that names the author but cannot authorize a commit - the half-written state
a hand-edited file can land in.
"""

# %% the scratch layout


@pytest.fixture
def git_identity_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    A scratch repository carrying the real scripts of both halves of the round trip,
    with nothing published to the notes remote yet.

    :param scratch_repository: The initialized scratch repository and notes remote.
    :return: The same repository, ready to publish a notes branch and run the hooks.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.SESSION_START_MESSAGES_SCRIPT.name,
        PluginLocation.SESSION_START_SCRIPT.name,
        SetupPluginLocation.GIT_IDENTITY_SAVING_SCRIPT.name,
        PluginLocation.PERSONAL_NOTES_WRITER_SCRIPT.name,
    )
    scratch_repository.write_setup_prerequisites()
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


def publish_notes_branch(
    repository: ScratchRepository, identity_file: str | None = None
) -> None:
    """
    Publish the notes file, and optionally a recorded identity, to the notes branch.

    :param repository: The fixture-built scratch repository.
    :param identity_file: The git-identity file's contents, or ``None`` to publish a
        notes branch that records no identity at all.
    """
    files = {ProjectLocation.PERSONAL_NOTES_DOCUMENT: "personal notes\n"}
    if identity_file is not None:
        files[ProjectLocation.GIT_IDENTITY] = identity_file
    repository.publish_notes_branch(files=files)


def run_session_start(
    repository: ScratchRepository,
) -> subprocess.CompletedProcess[str]:
    """
    Run the scratch layout's session-start.sh.

    :param repository: A fixture-built scratch repository.
    :return: The finished subprocess.
    """
    return repository.run_hook_script(
        script_name=PluginLocation.SESSION_START_SCRIPT.name
    )


# %% filling a gap in a clone that has no identity of its own


def test_sets_the_repository_local_identity_from_the_notes_branch(
    git_identity_repository: ScratchRepository,
):
    """
    Sets the repository local identity from the notes branch.
    """
    publish_notes_branch(
        git_identity_repository, RECORDED_IDENTITY.to_git_config_file()
    )
    git_identity_repository.clear_local_git_identity()

    result = run_session_start(git_identity_repository)

    assert result.returncode == 0, result.stderr
    assert git_identity_repository.local_git_identity() == RECORDED_IDENTITY


def test_reports_the_identity_it_set(git_identity_repository: ScratchRepository):
    """
    Reports the identity it set.
    """
    publish_notes_branch(
        git_identity_repository, RECORDED_IDENTITY.to_git_config_file()
    )
    git_identity_repository.clear_local_git_identity()

    result = run_session_start(git_identity_repository)

    assert summary_value(result.stdout, SummaryLine.GIT_IDENTITY) == summary_message(
        SummaryMessage.GIT_IDENTITY_WRITTEN,
        ScratchBranch.PERSONAL_NOTES,
        ProjectLocation.GIT_IDENTITY,
        f"{RECORDED_IDENTITY.name} <{RECORDED_IDENTITY.email}>",
    )


# %% an identity the clone already has


def test_leaves_an_identity_the_clone_already_has_untouched(
    git_identity_repository: ScratchRepository,
):
    """
    Leaves an identity the clone already has untouched.
    """
    publish_notes_branch(
        git_identity_repository, RECORDED_IDENTITY.to_git_config_file()
    )

    result = run_session_start(git_identity_repository)

    assert result.returncode == 0, result.stderr
    assert git_identity_repository.local_git_identity() == SCRATCH_IDENTITY


def test_reports_the_identity_it_left_alone(
    git_identity_repository: ScratchRepository,
):
    """
    Reports the identity it left alone.
    """
    publish_notes_branch(
        git_identity_repository, RECORDED_IDENTITY.to_git_config_file()
    )

    result = run_session_start(git_identity_repository)

    assert summary_value(result.stdout, SummaryLine.GIT_IDENTITY) == summary_message(
        SummaryMessage.CLONE_HAS_ITS_OWN_GIT_IDENTITY,
        f"{SCRATCH_IDENTITY.name} <{SCRATCH_IDENTITY.email}>",
    )


# %% a notes branch that records no identity


def test_writes_no_identity_when_none_is_recorded(
    git_identity_repository: ScratchRepository,
):
    """
    Writes no identity when none is recorded.
    """
    publish_notes_branch(git_identity_repository)
    git_identity_repository.clear_local_git_identity()

    result = run_session_start(git_identity_repository)

    assert result.returncode == 0, result.stderr
    assert git_identity_repository.local_git_identity() is None


def test_reports_that_no_identity_is_recorded(
    git_identity_repository: ScratchRepository,
):
    """
    Reports that no identity is recorded.
    """
    publish_notes_branch(git_identity_repository)

    result = run_session_start(git_identity_repository)

    assert summary_value(result.stdout, SummaryLine.GIT_IDENTITY) == summary_message(
        SummaryMessage.NO_GIT_IDENTITY_RECORDED,
        ScratchBranch.PERSONAL_NOTES,
        ProjectLocation.GIT_IDENTITY,
    )


# %% a recording that is only half there


def test_writes_neither_half_of_an_identity_that_has_no_email(
    git_identity_repository: ScratchRepository,
):
    """
    Writes neither half of an identity that has no email.
    """
    publish_notes_branch(git_identity_repository, IDENTITY_FILE_WITHOUT_EMAIL)
    git_identity_repository.clear_local_git_identity()

    result = run_session_start(git_identity_repository)

    assert result.returncode == 0, result.stderr
    assert git_identity_repository.local_git_identity() is None


def test_names_what_an_incomplete_recording_is_missing(
    git_identity_repository: ScratchRepository,
):
    """
    Names what an incomplete recording is missing.
    """
    publish_notes_branch(git_identity_repository, IDENTITY_FILE_WITHOUT_EMAIL)

    result = run_session_start(git_identity_repository)

    assert summary_value(result.stdout, SummaryLine.GIT_IDENTITY) == summary_message(
        SummaryMessage.GIT_IDENTITY_INCOMPLETE,
        ProjectLocation.GIT_IDENTITY,
        ScratchBranch.PERSONAL_NOTES,
    )


# %% recording an identity in the first place


def test_records_the_given_identity_on_the_notes_branch(
    git_identity_repository: ScratchRepository, tmp_path
):
    """
    Records the given identity on the notes branch.
    """
    publish_notes_branch(git_identity_repository)

    result = git_identity_repository.run_hook_script(
        "--name",
        RECORDED_IDENTITY.name,
        "--email",
        RECORDED_IDENTITY.email,
        script_name=SetupPluginLocation.GIT_IDENTITY_SAVING_SCRIPT.name,
    )

    assert result.returncode == 0, result.stderr
    checkout = git_identity_repository.clone_notes_branch(
        destination=tmp_path / "notes-checkout"
    )
    assert (
        GitIdentity.from_git_config_file(path=checkout / ProjectLocation.GIT_IDENTITY)
        == RECORDED_IDENTITY
    )


def test_recording_the_same_identity_again_pushes_nothing(
    git_identity_repository: ScratchRepository,
):
    """
    Recording the same identity again pushes nothing.
    """
    publish_notes_branch(git_identity_repository)
    arguments = (
        "--name",
        RECORDED_IDENTITY.name,
        "--email",
        RECORDED_IDENTITY.email,
    )
    git_identity_repository.run_hook_script(
        *arguments, script_name=SetupPluginLocation.GIT_IDENTITY_SAVING_SCRIPT.name
    )

    result = git_identity_repository.run_hook_script(
        *arguments, script_name=SetupPluginLocation.GIT_IDENTITY_SAVING_SCRIPT.name
    )

    assert result.returncode == 0, result.stderr
    assert "already up to date" in result.stdout


def test_refuses_to_record_an_identity_with_no_name(
    git_identity_repository: ScratchRepository,
):
    """
    Refuses to record an identity with no name.
    """
    publish_notes_branch(git_identity_repository)

    result = git_identity_repository.run_hook_script(
        "--email",
        RECORDED_IDENTITY.email,
        script_name=SetupPluginLocation.GIT_IDENTITY_SAVING_SCRIPT.name,
    )

    assert result.returncode == 1
    assert "--name" in result.stderr


def test_refuses_to_record_an_identity_with_no_email(
    git_identity_repository: ScratchRepository,
):
    """
    Refuses to record an identity with no email.
    """
    publish_notes_branch(git_identity_repository)

    result = git_identity_repository.run_hook_script(
        "--name",
        RECORDED_IDENTITY.name,
        script_name=SetupPluginLocation.GIT_IDENTITY_SAVING_SCRIPT.name,
    )

    assert result.returncode == 1
    assert "--email" in result.stderr


# %% reading the identity after another fetch


def test_reads_the_recorded_identity_after_another_fetch_moved_fetch_head(
    git_identity_repository: ScratchRepository,
):
    """
    Reads the recorded identity after another fetch moved fetch head.
    """
    publish_notes_branch(
        git_identity_repository, RECORDED_IDENTITY.to_git_config_file()
    )
    git_identity_repository.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        str(git_identity_repository.notes_remote_path),
        ScratchBranch.WORK,
    )

    recorded = git_identity_repository.configuration_output(
        command=f"{ShellConfigurationFunction.FETCH_PERSONAL_NOTES_BRANCH}"
        f' && git fetch --quiet "${{NOTES_REMOTE}}" {ScratchBranch.WORK}'
        f" && {ShellConfigurationFunction.RECORDED_GIT_IDENTITY}"
    )

    assert recorded == f"{RECORDED_IDENTITY.name}\t{RECORDED_IDENTITY.email}\n"


# %% colleagues sharing one notes branch

COLLEAGUE_IDENTITY = GitIdentity(name="Grace Hopper", email="grace@example.com")
"""
The identity of a colleague who shares the notes branch without owning its repository.
"""

COLLEAGUE_IDENTITY_PATH = (
    PersonalNotesProjectLocation.CONTRIBUTOR_GIT_IDENTITIES / "a-colleague"
)
"""
Where :data:`COLLEAGUE_IDENTITY` is recorded, as the colleague stub module prints it.
"""


@pytest.fixture
def colleague_repository(
    git_identity_repository: ScratchRepository,
) -> ScratchRepository:
    """
    The scratch repository as a colleague's session sees it: the package resolves the
    identity file to the colleague's own.

    :param git_identity_repository: The scratch repository carrying both halves.
    :return: The same repository, its identity lookup standing in for a colleague's.
    """
    git_identity_repository.install_package()
    git_identity_repository.replace_package_module(
        module=git_identity, stand_in=DatasetLocation.GIT_IDENTITY_OF_A_COLLEAGUE_STUB
    )
    return git_identity_repository


def test_a_colleague_s_session_takes_their_own_identity_not_the_owner_s(
    colleague_repository: ScratchRepository,
):
    """
    A colleague s session takes their own identity not the owner s.
    """
    colleague_repository.publish_notes_branch(
        files={
            ProjectLocation.PERSONAL_NOTES_DOCUMENT: "personal notes\n",
            ProjectLocation.GIT_IDENTITY: RECORDED_IDENTITY.to_git_config_file(),
            COLLEAGUE_IDENTITY_PATH: COLLEAGUE_IDENTITY.to_git_config_file(),
        }
    )
    colleague_repository.clear_local_git_identity()

    result = run_session_start(colleague_repository)

    assert result.returncode == 0, result.stderr
    assert colleague_repository.local_git_identity() == COLLEAGUE_IDENTITY


def test_a_colleague_without_a_recorded_identity_is_given_none(
    colleague_repository: ScratchRepository,
):
    """
    A colleague without a recorded identity is given none.
    """
    publish_notes_branch(colleague_repository, RECORDED_IDENTITY.to_git_config_file())
    colleague_repository.clear_local_git_identity()

    result = run_session_start(colleague_repository)

    assert result.returncode == 0, result.stderr
    assert colleague_repository.local_git_identity() is None


def test_a_colleague_records_their_identity_beside_the_owner_s(
    colleague_repository: ScratchRepository, tmp_path
):
    """
    A colleague records their identity beside the owner s.
    """
    publish_notes_branch(colleague_repository, RECORDED_IDENTITY.to_git_config_file())

    result = colleague_repository.run_hook_script(
        "--name",
        COLLEAGUE_IDENTITY.name,
        "--email",
        COLLEAGUE_IDENTITY.email,
        script_name=SetupPluginLocation.GIT_IDENTITY_SAVING_SCRIPT.name,
    )

    assert result.returncode == 0, result.stderr
    checkout = colleague_repository.clone_notes_branch(
        destination=tmp_path / "notes-checkout"
    )
    assert (
        GitIdentity.from_git_config_file(path=checkout / COLLEAGUE_IDENTITY_PATH)
        == COLLEAGUE_IDENTITY
    )
    assert (
        GitIdentity.from_git_config_file(path=checkout / ProjectLocation.GIT_IDENTITY)
        == RECORDED_IDENTITY
    )


def test_the_identity_paths_match_the_shell_configuration_that_owns_them(
    git_identity_repository: ScratchRepository,
):
    """
    :attr:`ProjectLocation.GIT_IDENTITY` and
    :attr:`PersonalNotesProjectLocation.CONTRIBUTOR_GIT_IDENTITIES` mirror two shell
    variables; this is what stops the mirrors drifting.
    """
    resolved = git_identity_repository.configuration_output(
        command='printf "%s\\n%s\\n" "${PERSONAL_GIT_IDENTITY_PATH}"'
        ' "${CONTRIBUTOR_GIT_IDENTITIES_DIRECTORY}"'
    )

    owner_path, contributors_directory = resolved.strip().split("\n")
    assert owner_path == ProjectLocation.GIT_IDENTITY.as_posix()
    assert (
        contributors_directory
        == PersonalNotesProjectLocation.CONTRIBUTOR_GIT_IDENTITIES.as_posix()
    )


# %% GitHub cannot say who is working


def run_session_start_without_an_answer_from_github(
    repository: ScratchRepository,
) -> subprocess.CompletedProcess[str]:
    """
    Run session-start.sh where the notes are on a GitHub repository and GitHub cannot be
    reached.

    :param repository: A scratch repository whose notes branch is published.
    :return: The finished subprocess.
    """
    shared_notes = Repository.parse(text="an-owner/a-team-project")
    repository.serve_notes_remote_as(clone_url=shared_notes.clone_url)
    with UnreachableGitHub.serve() as github:
        return repository.run_hook_script(
            **github.variables,
            script_name=PluginLocation.SESSION_START_SCRIPT.name,
        )


@pytest.mark.parametrize(
    "recorded_identities",
    [
        pytest.param(
            {ProjectLocation.GIT_IDENTITY: RECORDED_IDENTITY},
            id="only the owner's is recorded",
        ),
        pytest.param(
            {
                ProjectLocation.GIT_IDENTITY: RECORDED_IDENTITY,
                COLLEAGUE_IDENTITY_PATH: COLLEAGUE_IDENTITY,
            },
            id="a colleague's is recorded too",
        ),
    ],
)
def test_no_recorded_identity_is_taken_where_github_cannot_say_who_is_working(
    git_identity_repository: ScratchRepository,
    recorded_identities: dict[PurePath, GitIdentity],
):
    """
    The session may be a colleague's, whose commits would then carry the owner's name.
    """
    # a set up machine, as the refused network installs nothing
    git_identity_repository.install_package()
    git_identity_repository.install_package_environment()
    git_identity_repository.publish_notes_branch(
        files={
            ProjectLocation.PERSONAL_NOTES_DOCUMENT: "personal notes\n",
            **{
                path: identity.to_git_config_file()
                for path, identity in recorded_identities.items()
            },
        }
    )
    git_identity_repository.clear_local_git_identity()

    result = run_session_start_without_an_answer_from_github(git_identity_repository)

    assert result.returncode == 0, result.stderr
    assert git_identity_repository.local_git_identity() is None
    assert summary_value(result.stdout, SummaryLine.GIT_IDENTITY) == summary_message(
        SummaryMessage.GIT_IDENTITY_ACCOUNT_UNKNOWN
    )


def test_a_clone_s_own_identity_is_reported_where_github_cannot_say_who_is_working(
    git_identity_repository: ScratchRepository,
):
    """
    There is nothing to take, so there is nothing to ask about.
    """
    # a set up machine, as the refused network installs nothing
    git_identity_repository.install_package()
    git_identity_repository.install_package_environment()
    publish_notes_branch(
        git_identity_repository, RECORDED_IDENTITY.to_git_config_file()
    )

    result = run_session_start_without_an_answer_from_github(git_identity_repository)

    assert result.returncode == 0, result.stderr
    assert git_identity_repository.local_git_identity() == SCRATCH_IDENTITY
    assert summary_value(result.stdout, SummaryLine.GIT_IDENTITY) == summary_message(
        SummaryMessage.CLONE_HAS_ITS_OWN_GIT_IDENTITY,
        f"{SCRATCH_IDENTITY.name} <{SCRATCH_IDENTITY.email}>",
    )


@pytest.mark.parametrize(
    ("owner_identity_file", "message", "message_arguments"),
    [
        pytest.param(
            None,
            SummaryMessage.NO_GIT_IDENTITY_RECORDED,
            (ScratchBranch.PERSONAL_NOTES, ProjectLocation.GIT_IDENTITY),
            id="the owner's is not recorded",
        ),
        pytest.param(
            IDENTITY_FILE_WITHOUT_EMAIL,
            SummaryMessage.GIT_IDENTITY_INCOMPLETE,
            (ProjectLocation.GIT_IDENTITY, ScratchBranch.PERSONAL_NOTES),
            id="the owner's is incomplete",
        ),
    ],
)
def test_what_the_owner_s_record_lacks_is_said_where_github_is_silent(
    git_identity_repository: ScratchRepository,
    owner_identity_file: str | None,
    message: SummaryMessage,
    message_arguments: tuple[str, ...],
):
    """
    A clone with an identity of its own takes none, and can still record the owner's.
    """
    # a set up machine, as the refused network installs nothing
    git_identity_repository.install_package()
    git_identity_repository.install_package_environment()
    publish_notes_branch(git_identity_repository, owner_identity_file)

    result = run_session_start_without_an_answer_from_github(git_identity_repository)

    assert result.returncode == 0, result.stderr
    assert git_identity_repository.local_git_identity() == SCRATCH_IDENTITY
    assert summary_value(result.stdout, SummaryLine.GIT_IDENTITY) == summary_message(
        message, *message_arguments
    )
