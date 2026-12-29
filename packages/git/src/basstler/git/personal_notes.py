"""
The personal-notes branch as a clone finds and reads it: where it lives, fetching it and
the files on it.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePath

from basstler.class_property import classproperty
from basstler.credential_redaction import CredentialRedaction
from basstler.git_vocabulary.option import GitOption
from basstler.git.commands import GitCommandResult, GitCommandRunner
from basstler.git.exceptions import NotesBranchMissingError
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.reference import ReferenceNamespace, RevisionSuffix
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteSubcommand
from basstler.shell_configuration import (
    FetchedBranchReference,
    NotesSourceReference,
    PersonalNotesSetting,
    PersonalNotesSettingSource,
)
from basstler.text_file import UTF_8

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

    remote_source: PersonalNotesSettingSource = field(
        default=PersonalNotesSettingSource.DEFAULT, compare=False
    )
    """
    What named :attr:`remote`.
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
        remote = PersonalNotesSetting.REMOTE.resolve_with_source(
            project_root=project_root, environment=environment
        )
        return cls(
            remote=remote.value,
            remote_source=remote.source,
            branch=PersonalNotesSetting.BRANCH.resolve(
                project_root=project_root, environment=environment
            ),
            notes_path=PersonalNotesSetting.PATH.resolve(
                project_root=project_root, environment=environment
            ),
        )


# %% fetching


@dataclass(frozen=True, kw_only=True)
class NotesBranchFetch:
    """
    What fetching the notes branch from the candidate remotes came to.
    """

    remote: str | None = None
    """
    The remote that served the branch, ``None`` when none did.
    """

    failure: GitCommandResult | None = None
    """
    The failed command that leaves unknown whether a remote asked before :attr:`remote`,
    or any where none served the branch, has it; ``None`` when each said it has not.
    """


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

    @classmethod
    def from_clone(
        cls, *, git: GitCommandRunner, environment: Mapping[str, str]
    ) -> PersonalNotesBranch:
        """
        :param git: The clone, whose git config names the branch.
        :param environment: The environment to read the settings' variables from.
        :return: The branch the hooks resolve for that clone.
        """
        return cls(
            location=PersonalNotesLocation.resolve(
                project_root=git.working_directory, environment=environment
            ),
            git=git,
        )

    @classproperty
    def fetched_revision(cls) -> UnresolvedRevision:
        """
        The branch as the clone last fetched it.
        """
        return UnresolvedRevision(expression=FetchedBranchReference.PERSONAL_NOTES)

    def candidate_remotes(self) -> list[str]:
        """
        :return: The configured remote, then the current branch's upstream remote when
            that is a different one.
        """
        remotes = [self.location.remote]
        upstream = self.git.attempt(
            GitSubcommand.REVISION_PARSE,
            GitOption.ABBREVIATED_REFERENCE,
            GitOption.FULL_REFERENCE_NAME,
            RevisionSuffix.UPSTREAM_BRANCH,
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
        fetch = self.fetch_from_candidates()
        if fetch.remote is None and fetch.failure is not None:
            fetch.failure.raise_if_failed()
        return fetch.remote

    def fetch_from_candidates(self) -> NotesBranchFetch:
        """
        :meth:`fetch_unless_absent`, with the failure answered instead of raised, also
        where a later remote served the branch.
        """
        failures: dict[str, GitCommandResult] = {}
        for remote in self.candidate_remotes():
            fetched = self.fetch_attempt(remote=remote)
            if fetched.succeeded:
                return NotesBranchFetch(
                    remote=remote, failure=self.unexplained_failure(failures=failures)
                )
            failures[remote] = fetched
        return NotesBranchFetch(failure=self.unexplained_failure(failures=failures))

    def unexplained_failure(
        self, *, failures: Mapping[str, GitCommandResult]
    ) -> GitCommandResult | None:
        """
        :param failures: The failed fetch of the branch from each remote.
        :return: The first failed command that is not explained by its remote having no
            such branch, ``None`` when each is.
        """
        for remote, failure in failures.items():
            if self.git.is_unknown_remote_name(remote=remote):
                continue
            if failure.timed_out:
                return failure
            listing = self.git.attempt(
                RemoteSubcommand.LIST_REMOTE,
                GitOption.END_OF_OPTIONS,
                remote,
                f"{ReferenceNamespace.BRANCHES}/{self.location.branch}",
            )
            if not listing.succeeded:
                return listing
            if listing.output:
                return failure
        return None

    def fetch_attempt(self, *, remote: str) -> GitCommandResult:
        """
        :param remote: One of the candidates.
        :return: The fetch of the branch from it, into the references
            :meth:`fetch_if_present` names, whether or not it succeeded.
        """
        before = self.git.commit_or_none(revision=self.fetched_revision)
        fetched = self.git.attempt(
            RemoteSubcommand.FETCH,
            GitOption.QUIET,
            GitOption.NO_WRITE_FETCH_HEAD,
            GitOption.END_OF_OPTIONS,
            remote,
            f"+{ReferenceNamespace.BRANCHES}/{self.location.branch}:"
            f"{FetchedBranchReference.PERSONAL_NOTES}",
        )
        # Git refuses to move a reference another session of the clone moved meanwhile.
        if (
            not fetched.succeeded
            and self.git.commit_or_none(revision=self.fetched_revision) != before
        ):
            return self.fetch_attempt(remote=remote)
        if fetched.succeeded:
            self._keep_source(remote=remote)
        return fetched

    def take(self, *, reference: str, remote: str) -> None:
        """
        Make a copy of the branch fetched elsewhere the last one fetched, as
        :meth:`fetch_attempt` leaves it.

        :param reference: Where that copy is kept.
        :param remote: The candidate it was fetched from.
        """
        self.git.run(
            GitSubcommand.UPDATE_REFERENCE,
            FetchedBranchReference.PERSONAL_NOTES,
            reference,
        )
        self._keep_source(remote=remote)

    def _keep_source(self, *, remote: str) -> None:
        """
        :param remote: The candidate that served the notes just fetched, kept in its
            :meth:`source_reference` and :meth:`address_reference` where those can be
            written.
        """
        for reference in (
            self.source_reference(remote=remote),
            self.address_reference(remote=remote),
        ):
            self.git.attempt(
                GitSubcommand.UPDATE_REFERENCE,
                reference,
                FetchedBranchReference.PERSONAL_NOTES,
            )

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

    def text_of(self, *, path: str | PurePath) -> str | None:
        """
        :param path: A file's path from the branch's root.
        :return: Its text without the final newline on the branch as last fetched,
            ``None`` where that holds no such file.
        """
        return self.git.file_at(revision=self.fetched_revision, path=path)

    def source_reference(self, *, remote: str) -> str:
        """
        :param remote: One of the candidates.
        :return: The reference keeping what the remote last served.
        """
        if remote == self.location.remote:
            return NotesSourceReference.CONFIGURED_REMOTE
        return f"{NotesSourceReference.UPSTREAM_REMOTES}/{remote}"

    def address_reference(self, *, remote: str) -> str:
        """
        :param remote: A remote's name or address.
        :return: The reference keeping what its address last served, whichever setting
            or name led there. No credential in the address counts.
        """
        address = CredentialRedaction.from_environment().redacted(
            text=self.git.remote_address(remote=remote)
        )
        digest = hashlib.sha256(
            address.encode(UTF_8, errors="surrogateescape")
        ).hexdigest()
        return f"{NotesSourceReference.ADDRESSES}/{digest}"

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
            GitSubcommand.FOR_EACH_REFERENCE,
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
