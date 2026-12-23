"""
Integration tests for save-pr-progress.sh's size gate, run against a local bare
repository standing in for the personal-notes remote.
"""

from __future__ import annotations

from basstler.locations import FileSuffix

import subprocess
from enum import StrEnum

import pytest

from basstler.environment import GitHubCredentialVariable
from basstler.git.commands import GitCommandRunner
from basstler.git.local_repository import LocalRepository
from basstler.locations import PluginLocation, ProjectLocation
from basstler.personal_notes.locations import PersonalNotesProjectLocation
from basstler.personal_notes.progress_notes import (
    NoGitHubCredentialError,
)
from basstler.personal_notes.session_start_steps import ProgressNote
from basstler.plan.size_limits import DocumentMeasure

from basstler_testing.constants.notes import (
    ClaudeLocalSection,
    ProgressBranch,
    ScratchBranch,
)

from basstler_testing.constants.paths import PersonalNotesPath
from basstler_testing.scratch_repository import ScratchRepository
from basstler.text_file import TextFile


class HookFile(StrEnum):
    """
    The hook scripts a suite runs that the package does not name.
    """

    SAVE_PULL_REQUEST_PROGRESS = "save-pr-progress.sh"
    """
    Saves the current branch's progress notes to the personal-notes branch.
    """


@pytest.fixture
def progress_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    A scratch repository on a pull request branch, carrying the real save-pr-progress.sh
    and the package it checks the notes with.

    :param scratch_repository: The initialized scratch repository and notes remote.
    :return: The same repository, ready to run save-pr-progress.sh against.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        HookFile.SAVE_PULL_REQUEST_PROGRESS,
    )
    scratch_repository.install_package()
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES / "placeholder.md": "notes\n"}
    )
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


def save_progress(
    repository: ScratchRepository, progress: str, **environment: str
) -> subprocess.CompletedProcess[str]:
    """
    Write *progress* between CLAUDE.local.md's progress markers, then run the hook.

    :param repository: A fixture-built scratch repository.
    :param progress: The progress notes to save.
    :param environment: Variables to set for the hook.
    :return: The finished hook.
    """
    repository.write(
        relative_path=PersonalNotesPath.LOCAL_INSTRUCTIONS,
        content=ClaudeLocalSection.PULL_REQUEST_PROGRESS.around(content=progress),
    )
    return repository.run_hook_script(
        **environment, script_name=HookFile.SAVE_PULL_REQUEST_PROGRESS
    )


def saved_progress(
    repository: ScratchRepository, branch: str = ScratchBranch.WORK
) -> str:
    """
    :param repository: A fixture-built scratch repository.
    :param branch: The branch whose progress notes to read.
    :return: That branch's progress notes as the notes branch now holds them.
    """
    checkout = repository.clone_notes_branch(
        destination=repository.project_root.parent / "verify"
    )
    return TextFile(
        path=checkout
        / PersonalNotesProjectLocation.PULL_REQUEST_PROGRESS
        / f"{branch}{FileSuffix.MARKDOWN}"
    ).read()


def test_progress_within_the_limit_is_saved(progress_repository: ScratchRepository):
    """Progress within the limit is saved."""
    progress = "- Next: write the tests.\n"
    result = save_progress(progress_repository, progress)
    assert result.returncode == 0, result.stderr
    assert saved_progress(progress_repository) == progress


def test_progress_over_the_limit_is_refused_and_not_pushed(
    progress_repository: ScratchRepository,
):
    """Progress over the limit is refused and not pushed."""
    result = save_progress(
        progress_repository, "x" * (DocumentMeasure.PROGRESS_LENGTH.maximum + 1) + "\n"
    )
    assert result.returncode == 1
    assert DocumentMeasure.PROGRESS_LENGTH.description in result.stderr
    checkout = progress_repository.clone_notes_branch(
        destination=progress_repository.project_root.parent / "verify"
    )
    assert not (checkout / PersonalNotesProjectLocation.PULL_REQUEST_PROGRESS).exists()


# %% another branch than the one checked out


def test_a_named_branch_s_progress_is_saved_under_that_branch(
    progress_repository: ScratchRepository, tmp_path
):
    """
    A session working an item from a worktree keeps its own branch checked out in the
    project root, so the item's progress is saved under the branch it names.
    """
    progress = "- Next: resolve the review.\n"
    source = tmp_path / "item-progress.md"
    TextFile(path=source).write(text=progress)

    result = progress_repository.run_hook_script(
        "--branch",
        ProgressBranch.OPEN,
        "--source",
        str(source),
        script_name=HookFile.SAVE_PULL_REQUEST_PROGRESS,
    )

    assert result.returncode == 0, result.stderr
    assert saved_progress(progress_repository, ProgressBranch.OPEN) == progress


def test_a_named_branch_takes_the_progress_section_without_a_source(
    progress_repository: ScratchRepository,
):
    """A named branch takes the progress section without a source."""
    progress = "- Next: write the tests.\n"
    progress_repository.write(
        relative_path=PersonalNotesPath.LOCAL_INSTRUCTIONS,
        content=ClaudeLocalSection.PULL_REQUEST_PROGRESS.around(content=progress),
    )

    result = progress_repository.run_hook_script(
        "--branch", ProgressBranch.OPEN, script_name=HookFile.SAVE_PULL_REQUEST_PROGRESS
    )

    assert result.returncode == 0, result.stderr
    assert saved_progress(progress_repository, ProgressBranch.OPEN) == progress


def test_the_personal_notes_branch_is_refused_as_a_named_branch(
    progress_repository: ScratchRepository, tmp_path
):
    """
    Progress notes are never saved for the branch that keeps them.
    """
    source = tmp_path / "item-progress.md"
    TextFile(path=source).write(text="- Next: nothing.\n")

    result = progress_repository.run_hook_script(
        "--branch",
        ScratchBranch.PERSONAL_NOTES,
        "--source",
        str(source),
        script_name=HookFile.SAVE_PULL_REQUEST_PROGRESS,
    )

    assert result.returncode == 1


# %% pruning finished branches' notes


def test_without_a_credential_the_save_goes_ahead_unpruned(
    progress_repository: ScratchRepository,
):
    """
    A save without a GitHub token keeps every other branch's notes and still pushes.
    """
    other_notes = (
        PersonalNotesProjectLocation.PULL_REQUEST_PROGRESS
        / f"{ProgressBranch.MERGED}{FileSuffix.MARKDOWN}"
    )
    progress_repository.update_notes_branch_file(
        relative_path=other_notes, content="- Done.\n"
    )

    result = save_progress(
        progress_repository,
        "- Next: a step.\n",
        **{variable: "" for variable in GitHubCredentialVariable},
    )

    assert result.returncode == 0, result.stderr
    checkout = progress_repository.clone_notes_branch(
        destination=progress_repository.project_root.parent / "verify"
    )
    assert (checkout / other_notes).exists()
    assert str(NoGitHubCredentialError()) in result.stderr


# %% the project's commit hooks


def test_the_projects_commit_hooks_do_not_stop_the_save(
    progress_repository: ScratchRepository,
):
    """
    The project's pre-commit checks do not run on the notes branch, which carries none of
    the files they check.
    """
    progress_repository.reject_every_commit()
    progress = "- Next: write the tests.\n"

    result = save_progress(progress_repository, progress)

    assert result.returncode == 0, result.stderr
    assert saved_progress(progress_repository) == progress


# %% where the progress is saved and read


@pytest.mark.parametrize(
    "arguments",
    [
        ("-b", "team/a-topic"),
        (ScratchBranch.INITIAL,),
        ("-B", ScratchBranch.PERSONAL_NOTES),
        ("--detach",),
    ],
    ids=["a pull request's branch", "the default branch", "the notes branch", "none"],
)
def test_the_hooks_save_progress_where_the_session_start_reads_it(
    progress_repository: ScratchRepository, arguments: tuple[str, ...]
):
    """
    Both name one file for a branch, and none for the same checkouts.
    """
    progress_repository.run_git("checkout", "--quiet", *arguments)
    note = ProgressNote.of_checkout(
        repository=LocalRepository(
            git=GitCommandRunner(working_directory=progress_repository.project_root)
        ),
        notes_branch_name=ScratchBranch.PERSONAL_NOTES,
    )

    saved_at = progress_repository.configuration_output(
        command="pr_progress_path || true"
    )

    assert saved_at.strip() == ("" if note is None else note.path.as_posix())


# %% two sessions of one clone


def test_progress_is_saved_while_another_save_is_pushing(
    progress_repository: ScratchRepository,
):
    """
    A save that has not finished, or was cut off before it could clean up, does not stop
    the next one.
    """
    progress = "- Next: write the tests.\n"
    progress_repository.write(
        relative_path=PersonalNotesPath.LOCAL_INSTRUCTIONS,
        content=ClaudeLocalSection.PULL_REQUEST_PROGRESS.around(content=progress),
    )

    progress_repository.run_save_twice_at_once(
        script_name=HookFile.SAVE_PULL_REQUEST_PROGRESS
    )

    assert saved_progress(progress_repository) == progress
