"""
Integration tests for create-personal-notes-branch.sh.

Run against a scratch project root with a local bare repository standing in for the
personal-notes remote - no network access or real personal-notes branch involved.
"""

from __future__ import annotations

import pytest

from basstler.locations import PluginLocation, ProjectLocation

from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.scratch_repository import ScratchRepository


@pytest.fixture
def branch_creation_repository(
    scratch_repository: ScratchRepository,
) -> ScratchRepository:
    """
    A scratch repository carrying the branch creation script, checked out on a branch
    that was never pushed, so it tracks no upstream - the state every fresh session
    branch starts in.

    :param scratch_repository: The initialized scratch repository and notes remote.
    :return: The same repository, ready to run the script.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.name,
    )
    scratch_repository.write(relative_path="README.md", content="scratch project\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


def test_creates_the_branch_from_a_branch_with_no_upstream(
    branch_creation_repository: ScratchRepository,
) -> None:
    """
    A branch with no upstream has no fallback remote to check, which is an answer, not
    an error - so the script goes on to create the notes branch rather than exiting.
    """
    result = branch_creation_repository.run_hook_script(
        script_name=PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.name
    )

    assert result.returncode == 0, result.stderr
    published = branch_creation_repository.run_git_allowing_failure(
        "ls-remote",
        "--exit-code",
        "--heads",
        str(branch_creation_repository.notes_remote_path),
        ScratchBranch.PERSONAL_NOTES,
    )
    assert published.returncode == 0


@pytest.mark.usefixtures("old_git")
def test_a_git_before_2_42_creates_a_branch_of_one_empty_file(
    branch_creation_repository: ScratchRepository,
) -> None:
    """
    The branch shares no history with the project and holds none of its files.
    """
    result = branch_creation_repository.run_hook_script(
        script_name=PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.name
    )

    assert result.returncode == 0, result.stderr
    branch_creation_repository.run_git(
        "fetch",
        "--quiet",
        str(branch_creation_repository.notes_remote_path),
        ScratchBranch.PERSONAL_NOTES,
    )
    commits = branch_creation_repository.run_git("rev-list", "FETCH_HEAD").stdout
    assert len(commits.splitlines()) == 1
    published_files = branch_creation_repository.run_git(
        "ls-tree", "-r", "--name-only", "FETCH_HEAD"
    ).stdout.splitlines()
    notes = ProjectLocation.PERSONAL_NOTES_DOCUMENT.as_posix()
    assert published_files == [notes]
    assert (
        branch_creation_repository.run_git("show", f"FETCH_HEAD:{notes}").stdout == ""
    )


def test_a_branch_whose_name_ends_in_the_notes_branch_s_is_no_notes_branch(
    branch_creation_repository: ScratchRepository,
) -> None:
    """
    The remote has only a longer name, so the notes branch is still to be created.
    """
    branch_creation_repository.run_git(
        "push",
        "--quiet",
        str(branch_creation_repository.notes_remote_path),
        f"HEAD:refs/heads/someone/{ScratchBranch.PERSONAL_NOTES}",
    )

    result = branch_creation_repository.run_hook_script(
        script_name=PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.name
    )

    assert result.returncode == 0, result.stderr


# %% the project's commit hooks


def test_the_projects_commit_hooks_do_not_stop_creating_the_branch(
    branch_creation_repository: ScratchRepository,
) -> None:
    """
    The project's pre-commit checks do not run on the notes branch, which carries none
    of the files they check.
    """
    branch_creation_repository.reject_every_commit()

    result = branch_creation_repository.run_hook_script(
        script_name=PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.name
    )

    assert result.returncode == 0, result.stderr
    published = branch_creation_repository.run_git_allowing_failure(
        "ls-remote",
        "--exit-code",
        "--heads",
        str(branch_creation_repository.notes_remote_path),
        ScratchBranch.PERSONAL_NOTES,
    )
    assert published.returncode == 0
