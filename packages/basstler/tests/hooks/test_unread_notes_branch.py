"""
Tests for what the scripts that need the personal-notes branch say when a remote they
ask did not serve it.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

import pytest

from basstler.git_option import GitOption
from basstler.git_subcommand import GitSubcommand, RemoteAction, RemoteSubcommand
from basstler.locations import PluginLocation
from basstler.plan.item_bootstrap.vocabulary import PlanSavingOption
from basstler.plan.locations import PlanPluginLocation
from basstler.shell_configuration import FetchedBranchReference, PersonalNotesSetting
from basstler.text_file import TextFile
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.paths import PersonalNotesPath
from basstler_testing.scratch_repository import (
    ScratchRepository,
    initialize_bare_repository,
)

# %% the scripts that need the branch


class WrittenHere(StrEnum):
    """
    What the session has written and not saved.
    """

    FILE = "written-here.md"
    CONTENT = "- a rule\n"


@pytest.fixture
def session_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    :return: A scratch repository with the scripts that need the notes branch, something
        to save, and a notes remote that has no such branch.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name,
        PluginLocation.PULL_REQUEST_PROGRESS_SAVING_SCRIPT.name,
        PluginLocation.PERSONAL_NOTES_WRITER_SCRIPT.name,
        PluginLocation.PLAN_UPDATES_SINCE_SCRIPT.name,
        PlanPluginLocation.PLAN_SAVING_SCRIPT.name,
    )
    scratch_repository.install_package()
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.run_git(
        GitSubcommand.CHECKOUT,
        GitOption.QUIET,
        GitOption.NEW_BRANCH,
        ScratchBranch.WORK,
    )
    for path in (WrittenHere.FILE, PersonalNotesPath.LOCAL_INSTRUCTIONS):
        scratch_repository.write(relative_path=path, content=WrittenHere.CONTENT)
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


def track_a_fork(repository: ScratchRepository, *, origin: Path | None = None) -> str:
    """
    Name no notes remote, give ``origin`` no notes branch, and let the current branch
    track a second remote.

    :param repository: The repository whose remotes are set.
    :param origin: The bare repository ``origin`` is, the notes remote's by default.
    :return: The name of that remote.
    """
    repository.run_git(
        GitSubcommand.CONFIGURATION,
        GitOption.UNSET,
        PersonalNotesSetting.REMOTE.git_config_key,
    )
    repository.add_remote(
        name=PersonalNotesSetting.REMOTE.default,
        url=(origin or repository.notes_remote_path).as_posix(),
    )
    name = "fork"
    repository.add_remote(name=name, url=repository.notes_remote_path.as_posix())
    repository.run_git(RemoteSubcommand.PUSH, GitOption.QUIET, name, ScratchBranch.WORK)
    repository.run_git(
        GitSubcommand.BRANCH,
        GitOption.QUIET,
        GitOption.TRACKED_BRANCH,
        f"{name}/{ScratchBranch.WORK}",
    )
    return name


saving_arguments = [
    (PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name, ()),
    (
        PluginLocation.PULL_REQUEST_PROGRESS_SAVING_SCRIPT.name,
        ("--source", WrittenHere.FILE),
    ),
    (
        PluginLocation.PERSONAL_NOTES_WRITER_SCRIPT.name,
        ("--source", WrittenHere.FILE, "--destination", "a.md", "--message", "Add"),
    ),
    (
        PlanPluginLocation.PLAN_SAVING_SCRIPT.name,
        (
            "a-plan",
            PlanSavingOption.MANIFEST,
            WrittenHere.FILE,
            PlanSavingOption.ROADMAP,
            WrittenHere.FILE,
        ),
    ),
]
"""
Each script that saves to the notes branch, with arguments that have it save.
"""

every_script = pytest.mark.parametrize(
    ("script_name", "arguments"),
    saving_arguments + [(PluginLocation.PLAN_UPDATES_SINCE_SCRIPT.name, ("a-plan",))],
)
"""
Runs a test with each script that needs the notes branch.
"""


# %% why there is none


def test_a_named_remote_that_cannot_be_reached_is_not_said_to_lack_the_branch(
    session_repository: ScratchRepository,
):
    """
    Nobody is told to create a branch the named repository may have.
    """
    unreachable = session_repository.project_root.parent / "no-repository-here"
    session_repository.resolve_notes_remote_to(remote=unreachable)

    result = session_repository.run_hook_script(
        "a-plan", script_name=PluginLocation.PLAN_UPDATES_SINCE_SCRIPT.name
    )

    assert result.returncode == 1
    assert f"git {RemoteSubcommand.LIST_REMOTE} {unreachable}" in result.stderr
    assert PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.name not in (
        result.stderr
    )


@every_script
def test_a_tracked_remote_that_cannot_be_reached_is_not_said_to_lack_the_branch(
    session_repository: ScratchRepository,
    script_name: str,
    arguments: tuple[str, ...],
):
    """
    ``origin`` answers that it has none, which says nothing of the tracked remote.
    """
    fork = track_a_fork(session_repository)
    session_repository.run_git(
        GitSubcommand.REMOTE,
        RemoteAction.SET_URL,
        fork,
        (session_repository.project_root.parent / "no-repository-here").as_posix(),
    )

    result = session_repository.run_hook_script(*arguments, script_name=script_name)

    assert result.returncode == 1
    assert f"git {RemoteSubcommand.LIST_REMOTE} {fork}" in result.stderr
    assert PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.name not in (
        result.stderr
    )


@every_script
def test_a_branch_no_remote_has_is_to_be_created(
    session_repository: ScratchRepository,
    script_name: str,
    arguments: tuple[str, ...],
):
    """
    Both remotes answer that they have no such branch.
    """
    track_a_fork(session_repository)

    result = session_repository.run_hook_script(*arguments, script_name=script_name)

    assert result.returncode == 1
    assert PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.name in result.stderr


@every_script
def test_a_branch_the_clone_cannot_store_is_not_said_to_be_missing(
    session_repository: ScratchRepository,
    script_name: str,
    arguments: tuple[str, ...],
):
    """
    The tracked remote has the branch, and the fetched commit can be stored nowhere.
    """
    session_repository.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        session_repository.notes_remote_path.as_posix(),
        f"{ScratchBranch.WORK}:{ScratchBranch.PERSONAL_NOTES}",
    )
    fork = track_a_fork(
        session_repository,
        origin=initialize_bare_repository(
            path=session_repository.project_root.parent / "origin.git"
        ),
    )
    session_repository.lock_reference(reference=FetchedBranchReference.PERSONAL_NOTES)
    TextFile(
        path=session_repository.project_root / ".git/refs/basstler/notes-to-save"
    ).write(text="")

    result = session_repository.run_hook_script(*arguments, script_name=script_name)

    assert result.returncode == 1
    assert f"'{fork}' has the branch" in result.stderr
    assert PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.name not in (
        result.stderr
    )
