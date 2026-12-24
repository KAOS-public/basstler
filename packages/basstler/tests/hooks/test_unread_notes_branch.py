"""
Integration tests for what the scripts say when they get no personal-notes branch: none
of the remotes has it, or one of them could not be read.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.locations import PluginLocation
from basstler.plan.item_bootstrap.vocabulary import PlanSavingOption
from basstler.plan.locations import PlanPluginLocation
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.paths import PersonalNotesPath
from basstler_testing.scratch_repository import ScratchRepository

LOCAL_FILE = "written-here.md"
"""
A file with something to save.
"""

BRANCH_CREATION = PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.name
"""
The script a person is told to run when there is no notes branch.
"""

# %% the scripts that need the branch


@pytest.fixture
def session_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    :return: A scratch repository with the scripts that read or save notes, something to
        save, and a notes remote that has no notes branch.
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
    scratch_repository.run_git("checkout", "--quiet", "-b", ScratchBranch.WORK)
    for path in (LOCAL_FILE, PersonalNotesPath.LOCAL_INSTRUCTIONS):
        scratch_repository.write(relative_path=path, content="- a rule\n")
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


every_script = pytest.mark.parametrize(
    ("script_name", "arguments"),
    [
        (PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name, ()),
        (
            PluginLocation.PULL_REQUEST_PROGRESS_SAVING_SCRIPT.name,
            ("--source", LOCAL_FILE),
        ),
        (
            PluginLocation.PERSONAL_NOTES_WRITER_SCRIPT.name,
            ("--source", LOCAL_FILE, "--destination", "a.md", "--message", "Add"),
        ),
        (PluginLocation.PLAN_UPDATES_SINCE_SCRIPT.name, ("a-plan",)),
        (
            PlanPluginLocation.PLAN_SAVING_SCRIPT.name,
            (
                "a-plan",
                PlanSavingOption.MANIFEST,
                LOCAL_FILE,
                PlanSavingOption.ROADMAP,
                LOCAL_FILE,
            ),
        ),
    ],
)
"""
Runs a test with each script that needs the notes branch.
"""


# %% why there is none


@every_script
def test_a_remote_that_cannot_be_read_is_not_said_to_lack_the_branch(
    session_repository: ScratchRepository,
    tmp_path: Path,
    script_name: str,
    arguments: tuple[str, ...],
):
    """
    What git says is shown, and nobody is told to create a branch that may exist.
    """
    unreadable = tmp_path / "no-repository-here"
    session_repository.resolve_notes_remote_to(remote=unreadable)
    listing = session_repository.run_git_allowing_failure("ls-remote", str(unreadable))

    result = session_repository.run_hook_script(*arguments, script_name=script_name)

    assert result.returncode == 1
    assert listing.stderr.strip() in result.stderr
    assert BRANCH_CREATION not in result.stderr


@every_script
def test_a_branch_no_remote_has_is_to_be_created(
    session_repository: ScratchRepository,
    script_name: str,
    arguments: tuple[str, ...],
):
    """
    The remote answers that it has no such branch.
    """
    result = session_repository.run_hook_script(*arguments, script_name=script_name)

    assert result.returncode == 1
    assert BRANCH_CREATION in result.stderr
