"""
The personal-notes branch as this clone last fetched it, read once by everything in a
process that needs it.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path, PurePath

from basstler.credential_redaction import CredentialRedaction
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.personal_notes.branch import PersonalNotesBranch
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

    commit: GitCommit | None
    """
    The commit the branch was at, ``None`` where no remote has it.
    """

    @property
    def shown_serving_remote(self) -> str:
        """
        :attr:`serving_remote` as it may be printed, without a credential in it.
        """
        return CredentialRedaction.from_environment().redacted(text=self.serving_remote)

    def text_of(self, *, path: PurePath) -> str | None:
        """
        :param path: A file's path from the branch's root.
        :return: Its text without the final newline, ``None`` where there is no branch
            or no such file on it.
        :raises GitCommandFailed: If git cannot read the commit or the file.
        """
        if self.commit is None:
            return None
        return self.branch.git.read_file_at(commit=self.commit.object_hash, path=path)

    def whole_text_of(self, *, path: PurePath) -> str | None:
        """
        :meth:`text_of`, with the whitespace the file opens and ends with.
        """
        if self.commit is None:
            return None
        return self.branch.git.read_whole_file_at(
            commit=self.commit.object_hash, path=path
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

    remote: str | None = None
    """
    The remote the notes are kept on, a name or a URL, ``None`` for the one the clone's
    configuration names.
    """

    def read(self) -> FetchedNotes:
        """
        :meth:`SharedRead.read`.

        :raises GitCommandFailed: If a remote that may have the branch cannot be read.
        """
        git = GitCommandRunner.build_with_network_timeout(
            working_directory=self.project_root
        )
        configured = PersonalNotesBranch.from_clone(git=git, environment=os.environ)
        branch = replace(
            configured,
            location=replace(
                configured.location, remote=self.remote or configured.location.remote
            ),
        )
        fetched_before = git.commit_or_none(
            reference=FetchedBranchReference.PERSONAL_NOTES
        )
        if self.is_already_made and fetched_before is not None:
            return FetchedNotes(
                branch=branch,
                serving_remote=branch.serving_remote(),
                commit=GitCommit(object_hash=fetched_before),
            )
        serving_remote = branch.fetch_unless_absent()
        if serving_remote is None:
            return FetchedNotes(branch=branch, serving_remote=None, commit=None)
        fetched = git.commit_at(reference=FetchedBranchReference.PERSONAL_NOTES)
        return FetchedNotes(
            branch=branch,
            serving_remote=serving_remote,
            commit=GitCommit(object_hash=fetched),
        )
