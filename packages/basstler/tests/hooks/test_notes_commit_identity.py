"""
Tests of whom the shell scripts commit a save of the notes as, in a clone no session
start gave an identity.
"""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from basstler.git.environment import GitVariable
from basstler.git_configuration import GitConfigurationKey
from basstler.github.repository import Repository
from basstler.locations import PluginLocation, ProjectLocation
from basstler.text_file import TextFile

from basstler_testing.scratch_repository import (
    SCRATCH_IDENTITY,
    GitIdentity,
    IdentitySample,
    ScratchRepository,
)
from basstler_testing.unreachable_github import UnreachableGitHub


@pytest.fixture
def shared_notes() -> Repository:
    """
    A notes repository its owner shares with colleagues.
    """
    return Repository.parse(text="an-owner/a-team-project")


@pytest.fixture
def container_clone(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    A fresh clone in a cloud container, whose notes record their owner's identity.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.PERSONAL_NOTES_WRITER_SCRIPT.name,
    )
    scratch_repository.write(relative_path="README.md", content="scratch\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={
            ProjectLocation.PERSONAL_NOTES_DOCUMENT: "- a rule\n",
            ProjectLocation.GIT_IDENTITY: (
                IdentitySample.OWNER.value.to_git_config_file()
            ),
        }
    )
    scratch_repository.resolve_notes_remote_to()
    for name, value in scratch_repository.leave_identity_to_the_computer().items():
        monkeypatch.setenv(name, value)
    return scratch_repository


def identities_of_a_save(
    *, repository: ScratchRepository, variables: dict[str, str] | None = None
) -> tuple[GitIdentity, GitIdentity]:
    """
    Save a note with write-personal-notes-file.sh.

    :param repository: The clone.
    :param variables: The variables set for the script.
    :return: Whom the save was committed as.
    """
    assert repository.latest_notes_commit() == (SCRATCH_IDENTITY,) * 2
    note = repository.project_root.parent / "a-note.md"
    TextFile(path=note).write(text="- a note\n")

    result = repository.run_hook_script(
        "--source",
        note.as_posix(),
        "--destination",
        PurePosixPath("a-note.md").as_posix(),
        "--message",
        "Save a note",
        script_name=PluginLocation.PERSONAL_NOTES_WRITER_SCRIPT.name,
        **(variables or {}),
    )

    assert result.returncode == 0, result.stderr
    return repository.latest_notes_commit()


def test_an_unreachable_github_is_asked_once_and_names_nobody(
    container_clone: ScratchRepository, shared_notes: Repository
):
    """
    The session may be a colleague's, so git decides as for any commit, without waiting.
    """
    container_clone.serve_notes_remote_as(clone_url=shared_notes.clone_url)

    with UnreachableGitHub.serve() as github:
        saved_as = identities_of_a_save(
            repository=container_clone, variables=github.variables
        )

    assert saved_as == (IdentitySample.COMPUTER.value,) * 2
    assert len(github.requested_addresses) == 1


def test_whose_the_notes_are_is_asked_of_the_remote_that_served_them(
    container_clone: ScratchRepository, shared_notes: Repository
):
    """
    Notes on no GitHub repository are their one person's, but these came from
    :func:`shared_notes`, and GitHub does not say who the session is.
    """
    container_clone.keep_notes_upstream_only(
        origin_url="https://git.example.com/a-fork.git",
        upstream_url=shared_notes.clone_url,
    )

    with UnreachableGitHub.serve() as github:
        saved_as = identities_of_a_save(
            repository=container_clone, variables=github.variables
        )

    assert saved_as == (IdentitySample.COMPUTER.value,) * 2


def test_an_identity_set_for_the_command_wins(container_clone: ScratchRepository):
    """
    A git setting in the environment is the person's choice, as the clone's is.
    """
    chosen = IdentitySample.CHOSEN.value

    saved_as = identities_of_a_save(
        repository=container_clone,
        variables={
            GitVariable.CONFIGURATION_COUNT: "2",
            f"{GitVariable.CONFIGURATION_KEY_PREFIX}0": GitConfigurationKey.USER_NAME,
            f"{GitVariable.CONFIGURATION_VALUE_PREFIX}0": chosen.name,
            f"{GitVariable.CONFIGURATION_KEY_PREFIX}1": GitConfigurationKey.USER_EMAIL,
            f"{GitVariable.CONFIGURATION_VALUE_PREFIX}1": chosen.email,
        },
    )

    assert saved_as == (chosen,) * 2


def test_a_save_goes_on_where_git_refuses_the_recorded_name(
    container_clone: ScratchRepository,
):
    """
    Git commits as nobody whose name has no character it keeps.
    """
    container_clone.record_git_identity(
        identity=GitIdentity(name="<>", email=IdentitySample.OWNER.value.email)
    )

    assert identities_of_a_save(repository=container_clone) == (
        (IdentitySample.COMPUTER.value,) * 2
    )
