"""
A personal-notes branch keeping chosen files, for tests that read from the notes.
"""

from __future__ import annotations

from pathlib import PurePosixPath

from basstler.git.commands import GitCommandRunner
from basstler.personal_notes.branch import PersonalNotesBranch, PersonalNotesLocation

from basstler_testing.scratch_repository import ScratchRepository

# %% a notes branch keeping files


def notes_branch_keeping(
    scratch_repository: ScratchRepository,
    files: dict[PurePosixPath, str],
    fetched: bool = True,
) -> PersonalNotesBranch:
    """
    :param scratch_repository: A scratch clone.
    :param files: What its personal-notes branch keeps.
    :param fetched: Whether the clone has fetched that branch.
    :return: That branch.
    """
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(files=files)
    scratch_repository.resolve_notes_remote_to()
    branch = PersonalNotesBranch(
        location=PersonalNotesLocation.resolve(
            project_root=scratch_repository.project_root, environment={}
        ),
        git=GitCommandRunner(working_directory=scratch_repository.project_root),
    )
    if fetched:
        branch.fetch()
    return branch
