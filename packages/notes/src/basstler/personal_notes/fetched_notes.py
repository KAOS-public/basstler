"""
The personal-notes branch as this clone last fetched it, read once by everything in a
process that needs it.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path, PurePath

from basstler.git.commands import GitCommandRunner
from basstler.personal_notes.branch import PersonalNotesBranch, PersonalNotesLocation
from basstler.shared_read import SharedRead
from basstler.shell_configuration import FetchedBranchReference


@dataclass(frozen=True, kw_only=True)
class FetchedNotes:
    """
    The notes branch a clone holds after fetching it.
    """

    branch: PersonalNotesBranch
    """
    The branch that was fetched.
    """

    serving_remote: str | None
    """
    The remote it came from, ``None`` where no remote has it.
    """

    def text_of(self, *, path: PurePath) -> str | None:
        """
        :param path: A file's path from the branch's root.
        :return: Its text without the final newline, ``None`` where there is no branch
            or no such file on it.
        :raises GitCommandFailed: If git cannot read the branch or the file.
        """
        if self.serving_remote is None:
            return None
        return self.branch.git.read_file_at(
            commit=FetchedBranchReference.PERSONAL_NOTES, path=path
        )


@dataclass(frozen=True, kw_only=True)
class NotesFetch(SharedRead[FetchedNotes]):
    """
    The fetch of a clone's notes branch.
    """

    project_root: Path
    """
    The clone's root.
    """

    is_already_made: bool
    """
    Whether the clone fetched the branch just before, so no remote is asked again unless
    it holds none.
    """

    def read(self) -> FetchedNotes:
        """
        :meth:`SharedRead.read`.

        :raises GitCommandFailed: If a remote that may have the branch cannot be read.
        """
        git = GitCommandRunner.build_with_network_timeout(
            working_directory=self.project_root
        )
        branch = PersonalNotesBranch(
            location=PersonalNotesLocation.resolve(
                project_root=self.project_root, environment=os.environ
            ),
            git=git,
        )
        if self.is_already_made and git.commit_or_none(
            reference=FetchedBranchReference.PERSONAL_NOTES
        ):
            return FetchedNotes(branch=branch, serving_remote=branch.serving_remote())
        return FetchedNotes(branch=branch, serving_remote=branch.fetch_unless_absent())
