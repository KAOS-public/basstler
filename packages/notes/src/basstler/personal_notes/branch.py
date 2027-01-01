"""
Writing files onto the personal-notes branch.

Every write goes through a scratch worktree of the fetched branch, so the checkout a
session works in is never switched or touched.
"""

from __future__ import annotations

import os
import tempfile
from abc import abstractmethod
from collections.abc import Mapping
from contextlib import ExitStack
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path, PurePosixPath
from types import TracebackType

from krrood.patterns.interface import Interface

from basstler.directory_tree import DirectoryTree
from basstler.environment import EnvironmentFlag
from basstler.git.commit import GitCommit
from basstler.git.revision import Revision, UnresolvedRevision
from basstler.git_configuration import GitCommandSetting
from basstler.git_reference import ReferenceNamespace, SymbolicReference
from basstler.git_subcommand import (
    GitSubcommand,
    RemoteSubcommand,
    WorktreeAction,
)
from basstler.personal_notes.environment import NotesBasstlerVariable
from basstler.personal_notes.exceptions import (
    NotesNotStoredError,
    NotesPushRejectedError,
    NotesPushUnconfirmedError,
    NotesRepositoryNotReachedError,
    NotesRepositoryNotSavedToError,
    PointerNotFollowedError,
    PointerToNoOtherRepositoryError,
    UnsafeNotesPathError,
)
from basstler.git.commands import GitCommandResult, GitCommandRunner
from basstler.git.exceptions import NotesBranchMissingError
from basstler.git.personal_notes import PersonalNotesBranch
from basstler.github.client import GitHubAttemptClient, GitHubRestClient
from basstler.personal_notes.git_identity import CommitAuthor
from basstler.personal_notes.pointer import (
    NotesRepositoryPointer,
    PointerState,
)
from basstler.shell_configuration import (
    FetchedBranchReference,
    PersonalNotesSetting,
    PersonalNotesSettingSource,
)
from basstler.text_file import TextFile
from basstler.git_option import GitOption

NOTES_TO_SAVE_REFERENCES = "refs/basstler/notes-to-save"
"""
The directory of the references a save fetches the branch into, one per process and
removed at once, which :func:`fetch_notes_commit` of the hooks uses too.
"""

# %% fetching for a save


@dataclass(frozen=True, kw_only=True)
class FetchedNotes:
    """
    The notes branch as one remote served it.
    """

    remote: str
    """
    The remote, which a save of an edit to these notes is pushed to.
    """

    commit: GitCommit
    """
    The commit it served.
    """


@dataclass(frozen=True, kw_only=True)
class NotesToSaveFetch:
    """
    What fetching the notes branch for a save came to.
    """

    notes: FetchedNotes | None = None
    """
    The branch as a remote served it, ``None`` where the save is refused or the remote
    has no such branch.
    """

    refusal: NotesRepositoryNotSavedToError | NotesBranchMissingError | None = None
    """
    Why nothing may be saved, ``None`` where nothing stands against it.
    """

    @property
    def is_branch_missing(self) -> bool:
        """
        Whether the remote answered that it has no such branch.
        """
        return self.notes is None and self.refusal is None


@dataclass(frozen=True, kw_only=True)
class NotesToSave:
    """
    The notes a save edits, fetched only from the repository the save may go to.
    """

    branch: PersonalNotesBranch
    """
    The branch they are on.
    """

    def fetch(self) -> FetchedNotes:
        """
        :meth:`attempt_fetch`, with the refusal raised.

        :raises NotesRepositoryNotSavedToError: If the repository the notes are kept in
            cannot be read or is not known.
        :raises NotesBranchMissingError: If no remote asked has such a branch.
        """
        fetch = self.attempt_fetch()
        if fetch.refusal is not None:
            raise fetch.refusal
        return fetch.notes

    def attempt_fetch(self) -> NotesToSaveFetch:
        """
        :return: The branch from the repository a setting or a followed pointer names
            and no other, else from where :meth:`PersonalNotesBranch.fetch` reads it, or
            why it cannot be saved to.
        """
        named, origin = self.branch.location.remote, PersonalNotesSetting.REMOTE.default
        is_named = self.is_remote_named()
        if is_named and not self.branch.git.is_unknown_remote_name(remote=named):
            fetch = self.attempt_fetch_from(remote=named)
            return self.missing_from(named) if fetch.is_branch_missing else fetch
        on_origin = NotesToSaveFetch()
        if not self.branch.git.is_unknown_remote_name(remote=origin):
            on_origin = self.attempt_fetch_from(remote=origin)
        if on_origin.refusal is not None:
            return on_origin
        candidates = self.branch.candidate_remotes()
        if on_origin.notes is not None and (not is_named or origin in candidates):
            return on_origin
        for remote in candidates:
            if remote not in (named, origin):
                on_upstream = self.attempt_fetch_from(remote=remote)
                if not on_upstream.is_branch_missing:
                    return on_upstream
        return self.missing_from(*candidates)

    def already_fetched(self) -> FetchedNotes | None:
        """
        :return: The branch as the clone last fetched it, ``None`` where it is not known
            to come from the address the notes are kept at, so only a fetch says where a
            save may go.
        :raises PointerNotFollowedError: If the branch points to another repository.
        :raises PointerToNoOtherRepositoryError: If its pointer names none.
        """
        remote = self.branch.location.remote
        commit = self.branch.git.commit_or_none(
            revision=UnresolvedRevision(
                expression=self.branch.address_reference(remote=remote)
            )
        )
        if commit is None or commit != self.branch.git.commit_or_none(
            revision=self.branch.fetched_revision
        ):
            return None
        fetched = FetchedNotes(remote=remote, commit=commit)
        if self.is_remote_named():
            return fetched
        refusal = self.pointer_refusal(fetched=fetched)
        if refusal is not None:
            raise refusal
        return fetched

    def is_remote_named(self) -> bool:
        """
        :return: Whether a setting or a followed pointer names the notes' remote.
        """
        return (
            self.branch.location.remote != PersonalNotesSetting.REMOTE.default
            or self.branch.location.remote_source != PersonalNotesSettingSource.DEFAULT
        )

    def missing_from(self, *remotes: str) -> NotesToSaveFetch:
        """
        :param remotes: Every remote asked, none of which has the branch.
        :return: The refusal saying so.
        """
        return NotesToSaveFetch(
            refusal=NotesBranchMissingError(
                branch=self.branch.location.branch, attempted_remotes=remotes
            )
        )

    def attempt_fetch_from(self, *, remote: str) -> NotesToSaveFetch:
        """
        :param remote: The remote to ask.
        :return: The branch as it serves it, whatever other sessions of the clone fetch
            meanwhile, refused where the remote cannot be read, or holds a pointer and
            is not named for the notes.
        """
        own_reference = UnresolvedRevision(
            expression=f"{NOTES_TO_SAVE_REFERENCES}/{os.getpid()}"
        )
        branch_reference = (
            f"{ReferenceNamespace.BRANCHES}/{self.branch.location.branch}"
        )
        if not self.branch.git.attempt(
            RemoteSubcommand.FETCH,
            GitOption.QUIET,
            GitOption.NO_WRITE_FETCH_HEAD,
            GitOption.END_OF_OPTIONS,
            remote,
            f"+{branch_reference}:{own_reference}",
        ).succeeded:
            return self.explain_failed_fetch(remote=remote)
        commit = self.branch.git.commit_at(revision=own_reference)
        self.branch.git.attempt(
            GitSubcommand.UPDATE_REFERENCE,
            GitOption.DELETE_REFERENCE,
            str(own_reference),
        )
        fetched = FetchedNotes(remote=remote, commit=commit)
        self.keep(fetched=fetched)
        if self.is_remote_named() and remote == self.branch.location.remote:
            return NotesToSaveFetch(notes=fetched)
        refusal = self.pointer_refusal(fetched=fetched)
        return NotesToSaveFetch(
            notes=fetched if refusal is None else None, refusal=refusal
        )

    def explain_failed_fetch(self, *, remote: str) -> NotesToSaveFetch:
        """
        :param remote: The remote that did not serve the branch.
        :return: Why it did not, empty where it has no such branch.
        """
        found = self.branch.git.attempt(
            RemoteSubcommand.LIST_REMOTE,
            GitOption.END_OF_OPTIONS,
            remote,
            f"{ReferenceNamespace.BRANCHES}/{self.branch.location.branch}",
        )
        if not found.succeeded:
            return NotesToSaveFetch(
                refusal=NotesRepositoryNotReachedError(remote=remote)
            )
        if not found.output:
            return NotesToSaveFetch()
        return NotesToSaveFetch(
            refusal=NotesNotStoredError(
                remote=remote,
                git_directory=self.branch.git.common_directory(),
            )
        )

    def keep(self, *, fetched: FetchedNotes) -> None:
        """
        :param fetched: The branch as a remote now holds it, kept for whoever only reads
            the notes, where the clone's references can be written.
        """
        for reference in (
            FetchedBranchReference.PERSONAL_NOTES,
            self.branch.source_reference(remote=fetched.remote),
            self.branch.address_reference(remote=fetched.remote),
        ):
            self.branch.git.attempt(
                GitSubcommand.UPDATE_REFERENCE, reference, str(fetched.commit)
            )

    def pointer_refusal(
        self, *, fetched: FetchedNotes
    ) -> NotesRepositoryNotSavedToError | None:
        """
        :param fetched: The branch, from a remote that nothing names for the notes.
        :return: Why nothing may be saved to it, ``None`` where it holds no pointer to
            another repository.
        """
        pointer = NotesRepositoryPointer.at_commit(
            git=self.branch.git, commit=fetched.commit, remote=fetched.remote
        )
        if pointer.state is PointerState.NAMES_ANOTHER_REPOSITORY:
            return PointerNotFollowedError(remote=pointer.repository_address)
        if pointer.state is PointerState.NAMES_NO_OTHER_REPOSITORY:
            return PointerToNoOtherRepositoryError(remote=fetched.remote)
        return None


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
    A detached worktree of the notes branch in a temporary directory, removed on exit.
    The project's checkout hook does not run in it.
    """

    git: GitCommandRunner
    """
    The clone the worktree belongs to.
    """

    revision: Revision = PersonalNotesBranch.fetched_revision
    """
    What is checked out, by default what the clone fetched last.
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
        with ExitStack() as removal_unless_added:
            removal_unless_added.push(self)
            self.git.run(
                GitOption.CONFIGURATION,
                GitCommandSetting.NO_HOOKS,
                GitSubcommand.WORKTREE,
                WorktreeAction.ADD,
                GitOption.DETACH,
                GitOption.QUIET,
                str(self.directory),
                str(self.revision),
            )
            removal_unless_added.pop_all()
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
        self.git.attempt(
            GitSubcommand.WORKTREE,
            WorktreeAction.REMOVE,
            GitOption.FORCE,
            str(self.directory),
        )
        DirectoryTree(root=self.directory).remove()


class NotesEdit(Interface):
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
class NotesEditSequence(NotesEdit):
    """
    Edits made one after the other, which are saved together or not at all.
    """

    edits: tuple[NotesEdit, ...]
    """
    The edits, in the order they are made.
    """

    def apply(self, *, root: Path) -> None:
        for edit in self.edits:
            edit.apply(root=root)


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

    has_fetched_notes: bool = False
    """
    Whether the clone holds notes fetched just now, so the first attempt starts from
    those.
    """

    client: GitHubAttemptClient = field(default_factory=GitHubRestClient)
    """
    Asks GitHub whose recorded identity a commit takes.
    """

    def write(self, *, edit: NotesEdit, message: str) -> NotesWriteOutcome:
        """
        Apply *edit* to the latest notes branch in one commit, push it to the remote it
        was fetched from, and leave the clone holding it; a refused push is repeated onto
        what that remote then holds, unless that has the edit. The project's commit hooks
        do not run, and files the clone ignores are written too.

        :param edit: The change to make.
        :param message: The commit message.
        :raises NotesRepositoryNotSavedToError: If the repository the notes are kept in
            cannot be read or is not known, since nothing is saved anywhere else.
        :raises NotesBranchMissingError: If no remote has the branch.
        :raises NotesPushUnconfirmedError: If the branch cannot be read after a push git
            reports as failed.
        :raises NotesPushRejectedError: If every push attempt was rejected.
        :return: Whether anything was pushed.
        """
        notes = NotesToSave(branch=self.branch)
        fetched = notes.already_fetched() if self.has_fetched_notes else None
        push_error_output = ""
        for _ in range(self.push_attempts):
            fetched = fetched or notes.fetch()
            with ScratchWorktree(
                git=self.branch.git, revision=fetched.commit
            ) as worktree:
                edit.apply(root=worktree.working_directory)
                worktree.run(GitSubcommand.ADD, GitOption.ALL_CHANGES, GitOption.FORCE)
                if worktree.attempt(
                    GitSubcommand.DIFF, GitOption.STAGED, GitOption.QUIET
                ).succeeded:
                    return NotesWriteOutcome.UNCHANGED
                self._commit(worktree=worktree, message=message)
                push = self._push(worktree=worktree, remote=fetched.remote)
                if push.succeeded:
                    notes.keep(
                        fetched=replace(
                            fetched,
                            commit=worktree.commit_at(revision=UnresolvedRevision.head),
                        )
                    )
                    return NotesWriteOutcome.PUSHED
                push_error_output = push.error_output
                after_push = notes.attempt_fetch()
                if after_push.notes is None:
                    raise NotesPushUnconfirmedError(
                        branch=self.branch.location.branch,
                        remote=fetched.remote,
                        commit=worktree.commit_at(revision=UnresolvedRevision.head),
                    )
                fetched = after_push.notes
                if worktree.contains(
                    candidate=UnresolvedRevision.head, descendant=fetched.commit
                ):
                    return NotesWriteOutcome.PUSHED
                if self._is_edit_held(worktree=worktree, commit=fetched.commit):
                    return NotesWriteOutcome.UNCHANGED
        raise NotesPushRejectedError(
            branch=self.branch.location.branch,
            attempts=self.push_attempts,
            push_error_output=push_error_output,
        )

    def _commit(self, *, worktree: GitCommandRunner, message: str) -> None:
        """
        Commit what is staged in *worktree*, as the identity the notes record where the
        person set none.

        :param worktree: The checkout holding the edit.
        :param message: The commit message.
        """
        author = CommitAuthor.recorded_for_notes_commit(
            checkout=worktree, client=self.client
        )
        settings = () if author is None else author.transient_settings
        replace(worktree, settings=(*worktree.settings, *settings)).run(
            GitOption.CONFIGURATION,
            GitCommandSetting.NO_HOOKS,
            GitSubcommand.COMMIT,
            GitOption.QUIET,
            GitOption.MESSAGE,
            message,
        )

    def _push(self, *, worktree: GitCommandRunner, remote: str) -> GitCommandResult:
        """
        Push the commit made in *worktree*. The project's pre-push hook runs, but for the
        push of a write that hook starts.

        :param worktree: The checkout holding the commit.
        :param remote: The remote to push it to.
        :return: The finished push.
        """
        is_started_by_a_push = NotesBasstlerVariable.PUSHING_NOTES.is_true()
        return worktree.attempt(
            *(
                (GitOption.CONFIGURATION, GitCommandSetting.NO_HOOKS)
                if is_started_by_a_push
                else ()
            ),
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            GitOption.END_OF_OPTIONS,
            remote,
            f"{SymbolicReference.HEAD}:{self.branch.location.branch}",
            environment={NotesBasstlerVariable.PUSHING_NOTES: EnvironmentFlag.TRUE},
        )

    @staticmethod
    def _is_edit_held(*, worktree: GitCommandRunner, commit: GitCommit) -> bool:
        """
        :param worktree: The checkout holding the commit of the edit.
        :param commit: What the notes branch holds now.
        :return: Whether that leaves every file as the edit does, as where a hook its
            push ran saved the same.
        """
        edited, held = (
            set(
                worktree.run(
                    GitSubcommand.DIFF_TREE,
                    GitOption.RECURSIVE,
                    f"{SymbolicReference.HEAD}~1",
                    changed,
                ).split("\n")
            )
            for changed in (SymbolicReference.HEAD, str(commit))
        )
        return edited <= held
