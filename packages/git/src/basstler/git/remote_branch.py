"""
One branch of a remote, read and written without touching the working tree.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from basstler.credential_redaction import CredentialRedaction
from basstler.class_property import classproperty
from basstler.git.branch import Branch
from basstler.git.commands import CommitLease, GitCommandResult, ProposedPush
from basstler.git.commit import GitCommit
from basstler.git.remote import Remote
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.subcommand import RemoteSubcommand
from basstler.json_model import JSONSerializable
from basstler.standard_streams import StandardStreamHandler
from basstler.git_vocabulary.option import GitOption

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which warns of a fetch that failed.
"""

# %% the branch

FileContent = str | dict[str, Any] | JSONSerializable
"""
What a file is written from: its text, or a JSON object or a value written as one.
"""


@dataclass(frozen=True, kw_only=True)
class BranchTipRead:
    """
    What reading the tip of a remote's branch came to.
    """

    commit: GitCommit | None = None
    """
    The branch's tip commit, ``None`` when the remote has no such branch or the read
    failed.
    """

    failure: GitCommandResult | None = None
    """
    The failed command that leaves unknown what the branch holds, ``None`` when the
    remote answered.
    """


@dataclass(frozen=True, kw_only=True)
class RemoteBranch[RemoteType: Remote](Branch[RemoteType]):
    """
    One branch of one remote, read and written without touching the working tree.
    """

    @classproperty
    def local_reference_prefix(cls) -> str:
        """
        Where every fetched branch is kept, so a fetch never moves ``FETCH_HEAD`` under
        anyone else.
        """
        return "refs/basstler/remote-branches"

    @property
    def local_reference(self) -> UnresolvedRevision:
        """
        :return: Where a fetch of this branch is kept.
        """
        return UnresolvedRevision(
            expression=f"{self.local_reference_prefix}/{self.name}"
        )

    def exists(self) -> bool:
        """
        :return: Whether the remote can be reached and has this branch.
        """
        return bool(self.listing_attempt().output)

    def listing_attempt(self) -> GitCommandResult:
        """
        :return: The remote's listing of this branch, empty when it has none, failed when
            the remote cannot be read.
        """
        return self.repository.git.attempt(
            RemoteSubcommand.LIST_REMOTE,
            GitOption.HEADS,
            GitOption.END_OF_OPTIONS,
            self.repository.location,
            self.reference,
        )

    def fetch(self) -> GitCommit | None:
        """
        :return: The branch's tip commit, or ``None`` when the remote has no such branch
            or cannot be reached.
        """
        if not self.exists():
            return None
        return self.fetch_listed()

    def read_tip(self) -> GitCommit | None:
        """
        :meth:`fetch`, except that a remote that cannot be read is an error.

        :return: The branch's tip commit, or ``None`` when the remote has no such branch.
        :raises GitCommandFailed: If the remote cannot be read.
        """
        read = self.attempt_read_tip()
        if read.failure is not None:
            read.failure.raise_if_failed()
        return read.commit

    def attempt_read_tip(self) -> BranchTipRead:
        """
        :meth:`read_tip`, with the failure answered instead of raised.
        """
        listing = self.listing_attempt()
        if not listing.succeeded:
            return BranchTipRead(failure=listing)
        if not listing.output:
            return BranchTipRead()
        fetched = self.fetch_attempt()
        if not fetched.succeeded:
            return BranchTipRead(failure=fetched)
        return BranchTipRead(
            commit=self.repository.git.commit_at(revision=self.local_reference)
        )

    def fetch_listed(self) -> GitCommit:
        """
        :return: The tip commit of this branch, which the remote has.
        :raises GitCommandFailed: If the fetch fails.
        """
        self.fetch_attempt().raise_if_failed()
        return self.repository.git.commit_at(revision=self.local_reference)

    def fetch_if_reachable(self) -> GitCommit | None:
        """
        :meth:`fetch`, except that a fetch that fails is warned about instead of raised.

        :return: The branch's tip commit, ``None`` when the remote cannot be reached,
            has no such branch or refuses the fetch.
        """
        if not self.exists():
            return None
        fetched = self.fetch_attempt()
        if not fetched.succeeded:
            logger.warning(
                CredentialRedaction.from_environment().redacted(
                    text=f"could not fetch {self.name} from {self.repository.location}: "
                    f"{fetched.error_output}"
                )
            )
            return None
        return self.repository.git.commit_at(revision=self.local_reference)

    def fetch_attempt(self) -> GitCommandResult:
        """
        :return: The fetch of this branch into :attr:`local_reference`, whether or not it
            succeeded.
        """
        return self.repository.git.attempt(
            RemoteSubcommand.FETCH,
            GitOption.QUIET,
            GitOption.NO_TAGS,
            GitOption.NO_WRITE_FETCH_HEAD,
            GitOption.END_OF_OPTIONS,
            self.repository.location,
            f"+{self.reference}:{self.local_reference}",
        )

    def read_latest(self, *, path: str | Path) -> str | None:
        """
        :param path: The file's path from the branch's root.
        :return: Its text at the branch's current tip without the final newline, or
            ``None`` when the remote has no such branch or the branch no such file.
        """
        tip = self.fetch()
        return self.repository.git.file_at(revision=tip, path=path) if tip else None

    def read_file(self, *, path: str | Path) -> str | None:
        """
        :meth:`read_latest`, except that a remote or a file that cannot be read is an
        error.

        :raises GitCommandFailed: If the remote or the file cannot be read.
        """
        tip = self.read_tip()
        if tip is None:
            return None
        return self.repository.git.read_file_at(revision=tip, path=path)

    def read_every_latest(self, *, directory: str | Path, file_name: str) -> list[str]:
        """
        :param directory: A directory from the branch's root.
        :param file_name: The name of the files to read.
        :return: The text of every file of that name anywhere under the directory at
            the branch's current tip, in path order; empty when the remote has no such
            branch.
        :raises GitCommandFailed: If the remote cannot be read.
        """
        tip = self.read_tip()
        if tip is None:
            return []
        return [
            self.repository.git.file_at(revision=tip, path=path)
            for path in sorted(self.repository.git.paths_at(directory, revision=tip))
            if path.name == file_name
        ]

    def attempt_write(
        self, *, files: Mapping[str, FileContent], message: str, attempts: int = 3
    ) -> FileWrite:
        """
        Commit files onto the branch's latest tip and push them, again on top of another
        writer's commit when that landed first.

        :param files: What to write, by path, each without its final newline.
        :param message: The commit message.
        :param attempts: How many times to commit and push before giving up.
        :return: The last commit and its push, failed when every attempt was refused.
        """
        for _ in range(attempts):
            commit = self.commit_on(parent=self.fetch(), files=files, message=message)
            pushed = self.repository.git.push(
                proposed=ProposedPush(
                    remote=self.repository.location,
                    refspec=f"{commit}:{self.reference}",
                )
            )
            if pushed.succeeded:
                break
        return FileWrite(commit=commit, push=pushed)

    def write(
        self, *, files: Mapping[str, FileContent], message: str, attempts: int = 3
    ) -> GitCommit:
        """
        Like :meth:`attempt_write`, but a refused push is an error.

        :return: The pushed commit.
        :raises GitCommandFailed: If the last push is refused too.
        """
        written = self.attempt_write(files=files, message=message, attempts=attempts)
        written.push.raise_if_failed()
        return written.commit

    def attempt_create(
        self,
        *,
        parent: GitCommit,
        files: Mapping[str, FileContent],
        message: str,
        removed_paths: Collection[str] = (),
    ) -> FileWrite:
        """
        Commit files on top of another branch's commit and push them as this branch.

        :param parent: The commit to build on.
        :param files: What to write, by path, each without its final newline.
        :param message: The commit message.
        :param removed_paths: The parent's files the commit leaves out, by path.
        :return: The commit and its push, failed when the remote refused it.
        """
        commit = self.commit_on(
            parent=parent, files=files, message=message, removed_paths=removed_paths
        )
        return FileWrite(
            commit=commit,
            push=self.repository.git.push(
                proposed=ProposedPush(
                    remote=self.repository.location,
                    refspec=f"{commit}:{self.reference}",
                )
            ),
        )

    def create(
        self,
        *,
        parent: GitCommit,
        files: Mapping[str, FileContent],
        message: str,
        removed_paths: Collection[str] = (),
    ) -> GitCommit:
        """
        Like :meth:`attempt_create`, but a refused push is an error.

        :return: The pushed commit.
        :raises GitCommandFailed: If the remote refuses the push.
        """
        written = self.attempt_create(
            parent=parent, files=files, message=message, removed_paths=removed_paths
        )
        written.push.raise_if_failed()
        return written.commit

    def commit_on(
        self,
        *,
        parent: GitCommit | None,
        files: Mapping[str, FileContent],
        message: str,
        removed_paths: Collection[str] = (),
    ) -> GitCommit:
        """
        Commit files on top of a commit, a JSON object as its indented JSON text.

        :param parent: The commit to build on, ``None`` for a commit with no parent.
        :param files: What to write, by path, each without its final newline.
        :param message: The commit message.
        :param removed_paths: The parent's files the commit leaves out, by path.
        :return: The new commit.
        """
        texts = {}
        for path, content in files.items():
            document = (
                content.to_json() if isinstance(content, JSONSerializable) else content
            )
            texts[path] = (
                json.dumps(document, indent=2)
                if isinstance(document, dict)
                else document
            )
        return self.repository.git.commit_files(
            parent=parent, files=texts, message=message, removed_paths=removed_paths
        )

    def delete(self, *, tip: GitCommit | None = None) -> GitCommandResult:
        """
        Delete the branch from the remote.

        :param tip: The only tip to delete it at, ``None`` for whatever it is at.
        :return: The push deleting it, failed when the remote refused it.
        """
        return self.repository.git.push(
            proposed=ProposedPush(
                remote=self.repository.location,
                refspec=f":{self.reference}",
                lease=None
                if tip is None
                else CommitLease(reference=self.reference, commit=tip),
            )
        )


@dataclass(frozen=True, kw_only=True)
class FileWrite:
    """
    One commit of files onto a branch, and its push.
    """

    commit: GitCommit
    """
    The commit.
    """

    push: GitCommandResult
    """
    Its push, failed when the remote refused it.
    """
