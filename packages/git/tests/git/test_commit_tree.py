"""
Tests for reading the files of one commit.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.git.commit_tree import CommitTree

from basstler_testing.symbolic_link import SymbolicLink

# %% a commit of three files

BLANK_LINES_AROUND = PurePosixPath("blank-lines.txt")
"""
A file starting and ending with blank lines.
"""

NOT_TEXT = PurePosixPath("nested/picture.bin")
"""
A file whose bytes are not UTF-8.
"""

CONTENTS = {BLANK_LINES_AROUND: b"\n\ntext\n\n", NOT_TEXT: b"\xff\n\0"}
"""
The bytes of each file.
"""


@pytest.fixture
def tree(tmp_path: Path) -> CommitTree:
    """
    :return: A commit holding :data:`CONTENTS`.
    """
    git = GitCommandRunner(tmp_path)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Test Author")
    git.run("config", "user.email", "author@example.com")
    for path, content in CONTENTS.items():
        (tmp_path / path).parent.mkdir(exist_ok=True)
        (tmp_path / path).write_bytes(content)
    git.run("add", "--all")
    git.run("commit", "--quiet", "--message", "Files")
    return CommitTree(git, git.commit_at("HEAD"))


# %% reading


def test_contents_are_each_file_byte_for_byte(tree: CommitTree):
    """
    Blank lines around a file and bytes that are no text are read as the commit holds
    them.
    """
    assert tree.contents(tuple(CONTENTS)) == CONTENTS


def test_a_path_the_commit_does_not_hold_is_left_out(tree: CommitTree):
    """
    Only the paths the commit holds have a content.
    """
    assert tree.contents((PurePosixPath("missing.txt"), NOT_TEXT)) == {
        NOT_TEXT: CONTENTS[NOT_TEXT]
    }


def test_a_path_is_read_as_it_is_named_and_a_symbolic_link_is_told_from_a_file(
    tmp_path: Path,
):
    """
    A name outside ASCII is not quoted, so the file is found by it.
    """
    git = GitCommandRunner(tmp_path)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Test Author")
    git.run("config", "user.email", "author@example.com")
    named = PurePosixPath("café.py")
    base = git.commit_files(None, {str(named): "text"}, "File")
    link = PurePosixPath("link.py")
    tree = CommitTree(git, SymbolicLink(link, str(named)).commit_on(git, base))
    assert tree.contents((named,)) == {named: b"text\n"}
    assert (tree.file_paths, tree.symbolic_links) == ({named, link}, {link})
