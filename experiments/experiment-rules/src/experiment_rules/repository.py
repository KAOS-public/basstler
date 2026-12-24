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
                "--literal-pathspecs",
                "-c",
                "core.quotePath=false",
                *arguments,
            ],
            cwd=self.root,
            capture_output=True,
        )

    def output(self, *arguments: str) -> bytes:
        """
        :param arguments: What follows ``git``.
        :raises subprocess.CalledProcessError: If the command fails.
        """
        finished = self.attempt(*arguments)
        finished.check_returncode()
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

    def versions(self, *, commit: str, path: PurePosixPath) -> tuple[FileVersion, ...]:
        """
        :param commit: Where the history ends.
        :param path: A file or a folder.
        :return: Every version of the files there, the newest first.
        """
        marker = "commit "
        lines = self.text(
            "log",
            "--full-history",
            "--topo-order",
            "-m",
            "--root",
            "--raw",
            "--no-abbrev",
            "--no-renames",
            f"--format={marker}%H",
            commit,
            "--",
            path.as_posix(),
        ).splitlines()
        versions = []
        changing_commit = ""
        for line in filter(None, lines):
            if line.startswith(marker):
                changing_commit = line.removeprefix(marker)
                continue
            change, changed_path = line.split("\t", maxsplit=1)
            versions.append(
                FileVersion(
                    commit=changing_commit,
                    path=PurePosixPath(changed_path),
                    content_identifier=change.split()[3],
                )
            )
        return tuple(versions)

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
        :return: The files that were there and are different or gone, seen from the folder.
        """
        listed = self.text(
            "diff",
            "--name-only",
            "--no-renames",
            "--diff-filter=a",
            commit,
            now,
            "--",
            folder.as_posix(),
        )
        return tuple(
            PurePosixPath(line).relative_to(folder) for line in listed.splitlines()
        )

    @contextmanager
    def copy_of(self, *, commit: str) -> Iterator[Path]:
        """
        :param commit: The commit to copy.
        :return: A new folder that holds what is committed there and nothing else.
        """
        with TemporaryDirectory(prefix="experiment-rules-") as folder:
            archive = io.BytesIO(self.output("archive", "--format=tar", commit))
            with tarfile.open(fileobj=archive) as files:
                files.extractall(folder, filter="data")
            yield Path(folder)
