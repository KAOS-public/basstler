"""
The personal-notes branch: where it lives, fetching it, and writing files onto it.

Every write goes through a scratch worktree of the fetched branch, so the checkout a
session works in is never switched or touched.
"""

from __future__ import annotations

import tempfile
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path, PurePosixPath
from types import TracebackType

from basstler.directory_tree import DirectoryTree
from basstler.github.repository import Repository
from basstler.personal_notes.exceptions import (
    NotesBranchMissingError,
    NotesPushRejectedError,
    NotesRepositoryNotReachedError,
    PointerNotFollowedError,
    UnsafeNotesPathError,
)
from basstler.git.commands import GitCommandResult, GitCommandRunner
from basstler.locations import ProjectLocation
from basstler.shell_configuration import (
    FetchedBranchReference,
    NotesSourceReference,
    PersonalNotesSetting,
)
from basstler.text_file import TextFile
from basstler.git.command_options import GitOption

NO_HOOKS = "core.hooksPath=/dev/null"
"""
The git setting naming a hooks directory that holds no hooks, so git runs none.
"""

NOTES_REPOSITORY_POINTER_KEY = "notes.repository"
"""
The key naming the notes repository in the pointer on ``origin``'s notes branch, which
the shell configuration's ``NOTES_REPOSITORY_POINTER_KEY`` spells the same.
"""

# %% where the notes live


@dataclass(frozen=True, kw_only=True)
class PersonalNotesLocation:
    """
    Where a clone's personal notes are kept.
    """

    remote: str
    """
    The remote the notes branch is fetched from and pushed to: a name or a URL.
    """

    branch: str
    """
    The branch holding the notes.
    """

    notes_path: str
    """
    The personal-notes file, relative to the branch's root.
    """

    @classmethod
    def resolve(
        cls, *, project_root: Path, environment: Mapping[str, str]
    ) -> PersonalNotesLocation:
        """
        :param project_root: The clone whose git config to read.
        :param environment: The environment to read the settings' variables from.
        :return: The location the hooks resolve for that clone.
        """
        return cls(
            remote=PersonalNotesSetting.REMOTE.resolve(
                project_root=project_root, environment=environment
            ),
            branch=PersonalNotesSetting.BRANCH.resolve(
                project_root=project_root, environment=environment
            ),
            notes_path=PersonalNotesSetting.PATH.resolve(
                project_root=project_root, environment=environment
            ),
        )


# %% fetching


@dataclass(frozen=True, kw_only=True)
class PersonalNotesBranch:
    """
    The personal-notes branch, as one clone reaches it.
    """

    location: PersonalNotesLocation
    """
    Where the notes are kept.
    """

    git: GitCommandRunner
    """
    The clone that fetches the branch.
    """

    def candidate_remotes(self) -> list[str]:
        """
        :return: The configured remote, then the current branch's upstream remote when
            that is a different one.
        """
        remotes = [self.location.remote]
        upstream = self.git.attempt(
            "rev-parse",
            GitOption.ABBREVIATED_REFERENCE,
            GitOption.FULL_REFERENCE_NAME,
            "@{upstream}",
        )
        upstream_remote = upstream.output.split("/", 1)[0] if upstream.succeeded else ""
        if upstream_remote and upstream_remote not in remotes:
            remotes.append(upstream_remote)
        return remotes

    def fetch_if_present(self) -> str | None:
        """
        Fetch the branch into :attr:`FetchedBranchReference.PERSONAL_NOTES` from the
        first remote that has it, and keep it in that remote's :meth:`source_reference`
        where that can be written.

        :return: That remote, ``None`` when no candidate remote has the branch.
        """
        return next(
            (
                remote
                for remote in self.candidate_remotes()
                if self.fetch_attempt(remote=remote).succeeded
            ),
            None,
        )

    def fetch_unless_absent(self) -> str | None:
        """
        :meth:`fetch_if_present`, except that a remote that cannot say whether it has
        the branch is an error. A remote name this clone does not configure has none.

        :raises GitCommandFailed: If no remote served the branch and one of them cannot
            be read, or has the branch and did not serve it.
        """
        failures: dict[str, GitCommandResult] = {}
        for remote in self.candidate_remotes():
            fetched = self.fetch_attempt(remote=remote)
            if fetched.succeeded:
                return remote
            failures[remote] = fetched
        for remote, failure in failures.items():
            if self.git.is_unknown_remote_name(remote=remote):
                continue
            if failure.timed_out or self.git.run(
                "ls-remote", remote, f"refs/heads/{self.location.branch}"
            ):
                failure.raise_if_failed()
        return None

    def fetch_attempt(self, *, remote: str) -> GitCommandResult:
        """
        :param remote: One of the candidates.
        :return: The fetch of the branch from it, into the references
            :meth:`fetch_if_present` names, whether or not it succeeded.
        """
        fetched = self.git.attempt(
            "fetch",
            GitOption.QUIET,
            GitOption.NO_WRITE_FETCH_HEAD,
            remote,
            f"+refs/heads/{self.location.branch}:"
            f"{FetchedBranchReference.PERSONAL_NOTES}",
        )
        if fetched.succeeded:
            self.git.attempt(
                "update-ref",
                self.source_reference(remote=remote),
                FetchedBranchReference.PERSONAL_NOTES,
            )
        return fetched

    def fetch(self) -> str:
        """
        :meth:`fetch_if_present`, for a branch that has to exist.

        :return: The remote the branch was fetched from.
        :raises NotesBranchMissingError: If no candidate remote has the branch.
        """
        remote = self.fetch_if_present()
        if remote is None:
            raise NotesBranchMissingError(
                branch=self.location.branch,
                attempted_remotes=tuple(self.candidate_remotes()),
            )
        return remote

    def fetch_to_save(self) -> str:
        """
        :meth:`fetch`, for a save: where a remote other than the default is named for
        the notes, from that remote and no other.

        :return: The remote to push to, which the branch was fetched from.
        :raises NotesRepositoryNotReachedError: If the named remote cannot be read.
        :raises NotesBranchMissingError: If it, or every candidate remote, has no such
            branch.
        :raises PointerNotFollowedError: If the branch only points to another repository.
        """
        named = self.location.remote
        if (
            named == PersonalNotesSetting.REMOTE.default
            or self.git.is_unknown_remote_name(remote=named)
        ):
            remote = self.fetch()
            self.refuse_pointer_not_followed(served_by=remote)
            return remote
        if self.fetch_attempt(remote=named).succeeded:
            return named
        if not self.git.attempt("ls-remote", named).succeeded:
            raise NotesRepositoryNotReachedError(remote=named)
        raise NotesBranchMissingError(
            branch=self.location.branch, attempted_remotes=(named,)
        )

    def refuse_pointer_not_followed(self, *, served_by: str) -> None:
        """
        :param served_by: The remote the branch was fetched from.
        :raises PointerNotFollowedError: If the fetched branch points to another
            repository, and git config does not name the default remote over it.
        """
        pointer = self.git.attempt(
            "config",
            GitOption.BLOB,
            f"{FetchedBranchReference.PERSONAL_NOTES}:"
            f"{ProjectLocation.NOTES_REPOSITORY_POINTER.as_posix()}",
            GitOption.GET,
            NOTES_REPOSITORY_POINTER_KEY,
        )
        served_url = self.git.configured_remote_url(remote=served_by) or served_by
        if pointer.output in ("", served_url):
            return
        if (
            Repository.names_a_repository(url=pointer.output)
            and Repository.names_a_repository(url=served_url)
            and Repository.from_remote_url(url=pointer.output)
            == Repository.from_remote_url(url=served_url)
        ):
            return
        configured = self.git.attempt(
            "config", GitOption.GET, PersonalNotesSetting.REMOTE.git_config_key
        ).output
        if configured != PersonalNotesSetting.REMOTE.default:
            raise PointerNotFollowedError(remote=pointer.output)

    def source_reference(self, *, remote: str) -> str:
        """
        :param remote: One of the candidates.
        :return: The reference keeping what the remote last served.
        """
        if remote == self.location.remote:
            return NotesSourceReference.CONFIGURED_REMOTE
        return f"{NotesSourceReference.UPSTREAM_REMOTES}/{remote}"

    def serving_remote(self) -> str:
        """
        :return: The remote the fetched notes came from, whether a hook or :meth:`fetch`
            fetched them. Where several served that same commit, the first candidate.

        .. note::
            A remote counts only while its :meth:`source_reference` equals the notes'
            reference, so one whose reference could not be written is not taken as known.
            Where none counts, the configured one is named until the next fetch.
        """
        sources = self.git.attempt(
            "for-each-ref",
            GitOption.REFERENCE_NAME_FORMAT,
            f"{GitOption.POINTS_AT}={FetchedBranchReference.PERSONAL_NOTES}",
            NotesSourceReference.CONFIGURED_REMOTE,
            NotesSourceReference.UPSTREAM_REMOTES,
        ).output.splitlines()
        served_by = (
            source.removeprefix(f"{NotesSourceReference.UPSTREAM_REMOTES}/")
            for source in sources
        )
        return next(
            (
                remote
                for remote in (*self.candidate_remotes(), *served_by)
                if self.source_reference(remote=remote) in sources
            ),
            self.location.remote,
        )


# %% writing


class NotesWriteOutcome(StrEnum):
    """
    What a write did to the notes branch.
    """

    PUSHED = "pushed"
    """
    The changes were committed and pushed.
    """

    UNCHANGED = "unchanged"
    """
    The branch already held every change, so nothing was committed.
    """


@dataclass(kw_only=True)
class ScratchWorktree:
    """
    A detached worktree of :attr:`FetchedBranchReference.PERSONAL_NOTES` in a temporary
    directory, removed on exit.
    The project's checkout hook does not run in it.
    """

    git: GitCommandRunner
    """
    The clone the worktree belongs to.
    """

    directory: Path = field(init=False)
    """
    The worktree's root, once entered.
    """

    def __enter__(self) -> GitCommandRunner:
        """
        :return: A runner for the new worktree.
        """
        self.directory = Path(tempfile.mkdtemp())
        self.git.run(
            GitOption.CONFIGURATION,
            NO_HOOKS,
            "worktree",
            "add",
            GitOption.DETACH,
            GitOption.QUIET,
            str(self.directory),
            FetchedBranchReference.PERSONAL_NOTES,
        )
        return replace(self.git, working_directory=self.directory)

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """
        Remove the worktree, whether or not the write succeeded.
        """
        self.git.attempt("worktree", "remove", GitOption.FORCE, str(self.directory))
        DirectoryTree(root=self.directory).remove()


class NotesEdit(ABC):
    """
    A change made to a checkout of the notes branch, which a writer commits and pushes.
    """

    @abstractmethod
    def apply(self, *, root: Path) -> None:
        """
        Make the change.

        :param root: The root of a checkout of the latest notes branch.
        """


@dataclass(frozen=True, kw_only=True)
class NotesFileChanges(NotesEdit):
    """
    New contents for files on the notes branch.
    """

    changes: Mapping[PurePosixPath, str | None]
    """
    Each path relative to the branch's root, with its new content, or ``None`` to remove
    the file or directory there.
    """

    def __post_init__(self) -> None:
        """
        :raises UnsafeNotesPathError: If a path is absolute or contains ``..``.
        """
        for path in self.changes:
            if path.is_absolute() or ".." in path.parts:
                raise UnsafeNotesPathError(path=path)

    def apply(self, *, root: Path) -> None:
        for path, content in self.changes.items():
            target = root / path
            if content is None and target.is_dir():
                DirectoryTree(root=target).remove()
                continue
            if content is None:
                target.unlink(missing_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            TextFile(path=target).write(text=content)


@dataclass(frozen=True, kw_only=True)
class NotesBranchWriter:
    """
    Commits edits onto the personal-notes branch and pushes them.
    """

    branch: PersonalNotesBranch
    """
    The branch written to.
    """

    push_attempts: int = 1
    """
    How many times an edit is applied to the latest branch and pushed before a push the
    remote keeps rejecting is given up on.
    """

    def write(self, *, edit: NotesEdit, message: str) -> NotesWriteOutcome:
        """
        Apply *edit* to the latest notes branch in one commit, and push it to the remote
        it was fetched from; a rejected push is retried from a fresh fetch. The
        project's commit hooks do not run, since the branch carries none of the files
        they check, and files the clone ignores are written too.

        :param edit: The change to make.
        :param message: The commit message.
        :raises NotesRepositoryNotReachedError: If the repository named for the notes
            cannot be read, since nothing is saved anywhere else.
        :raises NotesBranchMissingError: If no remote has the branch.
        :raises NotesPushRejectedError: If every push attempt was rejected.
        :return: Whether anything was pushed.
        """
        for _ in range(self.push_attempts):
            remote = self.branch.fetch_to_save()
            with ScratchWorktree(git=self.branch.git) as worktree:
                edit.apply(root=worktree.working_directory)
                worktree.run("add", GitOption.ALL_CHANGES, GitOption.FORCE)
                if worktree.attempt(
                    "diff", GitOption.STAGED, GitOption.QUIET
                ).succeeded:
                    return NotesWriteOutcome.UNCHANGED
                worktree.run(
                    GitOption.CONFIGURATION,
                    NO_HOOKS,
                    "commit",
                    GitOption.QUIET,
                    GitOption.MESSAGE,
                    message,
                )
                if worktree.attempt(
                    "push",
                    GitOption.QUIET,
                    remote,
                    f"HEAD:{self.branch.location.branch}",
                ).succeeded:
                    return NotesWriteOutcome.PUSHED
        raise NotesPushRejectedError(
            branch=self.branch.location.branch, attempts=self.push_attempts
        )
