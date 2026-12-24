"""
The git repository an experiment lives in.
"""

from __future__ import annotations

import io
import os
import subprocess
import tarfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from experiment_rules.exceptions import GitFailed

# %% versions


@dataclass(frozen=True)
class FileVersion:
    """
    The content one commit gave a file.
    """

    commit: str
    """
    The full id of the commit.
    """

    path: PurePosixPath
    """
    The file, seen from the repository's root.
    """

    content_identifier: str
    """
    Git's id of the content; only zeros where the commit deleted the file.
    """

    @property
    def is_deletion(self) -> bool:
        """
        Whether the commit deleted the file.
        """
        return not self.content_identifier.strip("0")


# %% the repository


def literal_pathspec(*, path: PurePosixPath) -> str:
    """
    :param path: A file or folder, seen from the repository's root.
    :return: Git's pathspec for exactly this path.
    """
    return f":(top,literal){'/'.join(path.parts)}"


@dataclass(frozen=True)
class Repository:
    """
    A git repository, only ever read.
    """

    root: Path
    """
    Its top folder.
    """

    @classmethod
    def containing(cls, *, folder: Path) -> Repository:
        """
        :param folder: A folder inside the repository.
        """
        return cls(root=Path(cls(root=folder).text("rev-parse", "--show-toplevel")))

    def attempt(self, *arguments: str) -> subprocess.CompletedProcess[bytes]:
        """
        :param arguments: What follows ``git``.
        :return: How the command ended, whether or not it failed.
        """
        return subprocess.run(
            [
                "git",
                "--no-replace-objects",
                "-c",
                "core.autocrlf=false",
                "-c",
                "core.eol=lf",
                *arguments,
            ],
            cwd=self.root,
            capture_output=True,
        )

    def output(self, *arguments: str) -> bytes:
        """
        :param arguments: What follows ``git``.
        :raises GitFailed: If the command fails.
        """
        finished = self.attempt(*arguments)
        if finished.returncode:
            raise GitFailed(
                command=" ".join(arguments),
                message=os.fsdecode(finished.stderr).strip(),
            )
        return finished.stdout

    def text(self, *arguments: str) -> str:
        """
        :param arguments: What follows ``git``.
        :return: What it printed, without the last line end.
        """
        return os.fsdecode(self.output(*arguments)).rstrip("\n")

    @property
    def cut_off_commits(self) -> frozenset[str]:
        """
        The commits whose own history was left out of this clone.
        """
        listed = self.root / self.text("rev-parse", "--git-path", "shallow")
        lines = listed.read_bytes().split() if listed.is_file() else ()
        return frozenset(os.fsdecode(line) for line in lines)

    def versions(self, *, commit: str, pathspec: str) -> tuple[FileVersion, ...]:
        """
        :param commit: Where the history ends.
        :param pathspec: The files, as git's pathspec.
        :return: Every version of the files there, the newest first.
        """
        listed = self.text(
            "log",
            "--full-history",
            "--topo-order",
            "-m",
            "--root",
            "--raw",
            "--no-abbrev",
            "--no-renames",
            "-z",
            "--format=%H",
            commit,
            "--",
            pathspec,
        )
        versions = []
        changing_commit = ""
        parts = (part.lstrip("\n") for part in listed.split("\0"))
        for part in filter(None, parts):
            if not part.startswith(":"):
                changing_commit = part
                continue
            versions.append(
                FileVersion(
                    commit=changing_commit,
                    path=PurePosixPath(next(parts)),
                    content_identifier=part.split()[3],
                )
            )
        return tuple(versions)

    def content(self, *, version: FileVersion) -> bytes:
        """
        :param version: A version that is no deletion.
        """
        return self.output("cat-file", "blob", version.content_identifier)

    def is_ancestor(self, *, ancestor: str, descendant: str) -> bool:
        """
        :param ancestor: A commit.
        :param descendant: Another commit.
        :return: Whether the first is part of the second's history.
        """
        arguments = ("merge-base", "--is-ancestor", ancestor, descendant)
        return self.attempt(*arguments).returncode == 0

    def content_identifier(self, *, commit: str, path: PurePosixPath) -> str | None:
        """
        :param commit: A commit.
        :param path: A file.
        :return: Git's id of the content it had there, or ``None`` if it was not there.
        """
        found = self.attempt("rev-parse", "--verify", f"{commit}:{path.as_posix()}")
        return None if found.returncode else os.fsdecode(found.stdout).strip()

    def files_changed_since(
        self, *, commit: str, now: str, folder: PurePosixPath
    ) -> tuple[PurePosixPath, ...]:
        """
        :param commit: The earlier commit.
        :param now: The later commit.
        :param folder: Where to look.
        :return: The files that are new, different or gone, seen from the folder.
        """
        listed = self.text(
            "diff",
            "--name-only",
            "--no-renames",
            "-z",
            commit,
            now,
            "--",
            literal_pathspec(path=folder),
        )
        return tuple(
            PurePosixPath(path).relative_to(folder)
            for path in filter(None, listed.split("\0"))
        )

    @contextmanager
    def copy_of(self, *, commit: str, folder: PurePosixPath) -> Iterator[Path]:
        """
        Links are left out, because what they lead to can change unseen.

        :param commit: The commit to copy.
        :param folder: The folder to copy.
        :return: A new folder that holds the files committed there and nothing else.
        """
        with TemporaryDirectory(prefix="experiment-rules-") as copy:
            content = self.output(
                "archive", "--format=tar", commit, "--", literal_pathspec(path=folder)
            )
            with tarfile.open(fileobj=io.BytesIO(content)) as archive:
                files = [member for member in archive if not member.issym()]
                archive.extractall(copy, members=files, filter="data")
            yield Path(copy) / folder
