"""
Tests for :mod:`basstler.git.commit_tree`: reading and searching the files of one
commit.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.git.commit_tree import CommitTree, CommittedFile

from .test_commands import committed_repository
from basstler.git.revision import UnresolvedRevision

# %% a commit's files


@pytest.fixture
def files_to_commit() -> dict[PurePosixPath, CommittedFile]:
    """
    :return: A text, an executable and a binary file, by path.
    """
    return {
        PurePosixPath("notes.txt"): CommittedFile(
            content=b"plain text\n", is_executable=False
        ),
        PurePosixPath("bin/run.sh"): CommittedFile(
            content=b"echo run\n", is_executable=True
        ),
        PurePosixPath("data/blob.bin"): CommittedFile(
            content=b"\x00\xff\x00", is_executable=False
        ),
    }


@pytest.fixture
def committed_tree(
    tmp_path: Path, files_to_commit: dict[PurePosixPath, CommittedFile]
) -> CommitTree:
    """
    :return: A commit of *files_to_commit* in a new repository.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Test Author")
    git.run("config", "user.email", "author@example.com")
    for path, file in files_to_commit.items():
        written = tmp_path / path
        written.parent.mkdir(parents=True, exist_ok=True)
        written.write_bytes(file.content)
    git.run("add", "--all")
    for path, file in files_to_commit.items():
        if file.is_executable:
            git.run("update-index", "--chmod=+x", path.as_posix())
    git.run("commit", "--quiet", "-m", "Commit the files")
    return CommitTree(git=git, commit=git.commit_at(revision=UnresolvedRevision.head))


def test_every_file_of_a_commit_is_read_with_its_bytes_and_mode(
    committed_tree: CommitTree,
    files_to_commit: dict[PurePosixPath, CommittedFile],
):
    """
    Text, executable and binary files come back as they were committed.
    """
    assert committed_tree.committed_files == files_to_commit


# %% the files a commit holds


@pytest.mark.parametrize(
    ("path", "held"),
    [("package/__init__.py", True), ("package", False), ("absent.py", False)],
)
def test_a_commit_holds_only_its_files(tmp_path: Path, path: str, held: bool):
    """
    A commit holds a file at the path of each of its files, not at a directory's.
    """
    git, commit = committed_repository(tmp_path, {"package/__init__.py": ""})

    assert CommitTree(git=git, commit=commit).holds(path=PurePosixPath(path)) is held
