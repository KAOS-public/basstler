"""
Integration tests for create-personal-notes-branch.sh.

Run against a scratch project root with a local bare repository standing in for the
personal-notes remote - no network access or real personal-notes branch involved.
"""

from __future__ import annotations

import pytest

from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import ReferenceNamespace, SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteSubcommand
from basstler.locations import PluginLocation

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
        RemoteSubcommand.LIST_REMOTE,
        GitOption.EXIT_CODE,
        GitOption.HEADS,
        str(branch_creation_repository.notes_remote_path),
        ScratchBranch.PERSONAL_NOTES,
    )
    assert published.returncode == 0


def test_a_branch_whose_name_ends_in_the_notes_branch_s_is_no_notes_branch(
    branch_creation_repository: ScratchRepository,
) -> None:
    """
    The remote has only a longer name, so the notes branch is still to be created.
    """
    branch_creation_repository.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        str(branch_creation_repository.notes_remote_path),
        f"{SymbolicReference.HEAD}:{ReferenceNamespace.BRANCHES}/someone/{ScratchBranch.PERSONAL_NOTES}",
    )

    result = branch_creation_repository.run_hook_script(
        script_name=PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.name
    )

    assert result.returncode == 0, result.stderr


def test_the_branch_is_published_where_a_tag_has_its_name(
    branch_creation_repository: ScratchRepository,
) -> None:
    """
    The branch is named in full, which no tag can be taken for.
    """
    branch_creation_repository.run_git(GitSubcommand.TAG, ScratchBranch.PERSONAL_NOTES)

    result = branch_creation_repository.run_hook_script(
        script_name=PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.name
    )

    assert result.returncode == 0, result.stderr
    published = branch_creation_repository.run_git(
        GitSubcommand.FOR_EACH_REFERENCE,
        GitOption.REFERENCE_NAME_FORMAT,
        cwd=branch_creation_repository.notes_remote_path,
    ).stdout.splitlines()
    assert published == [
        f"{ReferenceNamespace.BRANCHES}/{ScratchBranch.PERSONAL_NOTES}"
    ]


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
        RemoteSubcommand.LIST_REMOTE,
        GitOption.EXIT_CODE,
        GitOption.HEADS,
        str(branch_creation_repository.notes_remote_path),
        ScratchBranch.PERSONAL_NOTES,
    )
    assert published.returncode == 0
