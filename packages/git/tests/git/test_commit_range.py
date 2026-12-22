"""
Tests for reading the change between two commits.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import pytest

from basstler.git.commands import GitCommandRunner
from basstler_testing.symbolic_link import SymbolicLink
from basstler.git.commit_range import ChangedLines, CommitRange

# %% a range of two commits

KEPT = PurePosixPath("kept.txt")
"""
The file both commits hold, edited between them.
"""

UNTOUCHED = PurePosixPath("untouched.txt")
"""
The file both commits hold unchanged.
"""

ADDED = PurePosixPath("added.txt")
"""
The file only the head commit holds.
"""


@pytest.fixture
def commit_range(tmp_path: Path) -> CommitRange:
    """
    :return: A base commit and a head commit editing one file and adding another.
    """
    git = GitCommandRunner(tmp_path)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Test Author")
    git.run("config", "user.email", "author@example.com")
    base = git.commit_files(
        None, {str(KEPT): "one\ntwo\nthree\n", str(UNTOUCHED): "same\n"}, "Base"
    )
    head = git.commit_files(
        base, {str(KEPT): "one\nTWO\nthree\n", str(ADDED): "new\n"}, "Head"
    )
    return CommitRange(git, base, head)


# %% edited lines


def test_edited_lines_are_the_removed_and_added_lines_without_hunk_headers(
    commit_range: CommitRange,
):
    """
    A file's edited lines are its removed and added lines, each behind its sign.
    """
    assert commit_range.edited_lines(KEPT) == ("-two", "+TWO")


def test_a_file_the_range_leaves_alone_has_no_edited_lines(
    commit_range: CommitRange,
):
    """
    A file both commits hold unchanged has no edited lines.
    """
    assert commit_range.edited_lines(UNTOUCHED) == ()


# %% file versions


def test_file_versions_read_only_the_paths_asked_for(commit_range: CommitRange):
    """
    Naming paths reads the versions of only those changed files.
    """
    assert [file.path for file in commit_range.file_versions(frozenset({ADDED}))] == [
        ADDED
    ]


# %% the trees of both ends


@pytest.mark.parametrize(
    ("path", "in_base", "in_head"),
    [(KEPT, True, True), (ADDED, False, True)],
)
def test_each_end_of_the_range_holds_its_own_files(
    commit_range: CommitRange, path: PurePosixPath, in_base: bool, in_head: bool
):
    """
    The base and head trees hold the files of their own commit.
    """
    assert (
        commit_range.base_tree.holds(path),
        commit_range.head_tree.holds(path),
    ) == (in_base, in_head)


# %% changed lines


def test_changed_lines_are_the_runs_each_commit_holds_alone(tmp_path: Path):
    """
    A changed line reading like a patch's own headers, a last line without a line break
    and bytes that are no text are counted as the lines they are; a binary file has
    none.
    """
    git = GitCommandRunner(tmp_path)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Test Author")
    git.run("config", "user.email", "author@example.com")
    versions = [
        {
            "edited.txt": b"one\n-- a\nthree\nfour",
            "removed.txt": b"diff --git a b\n",
            "binary.bin": b"\0\n",
        },
        {
            "edited.txt": b"one\n++ b\n@@ -1 +1 @@\nthree\nfour\n",
            "with space.txt": b"\xff\nsecond\n",
            "binary.bin": b"\0\0\n",
        },
    ]
    commits = []
    for files in versions:
        git.run("rm", "-r", "--quiet", "--ignore-unmatch", ".")
        for name, content in files.items():
            (tmp_path / name).write_bytes(content)
        git.run("add", "--all")
        git.run("commit", "--quiet", "--message", "Version")
        commits.append(git.commit_at("HEAD"))
    assert CommitRange(git, *commits).changed_lines() == (
        ChangedLines(PurePosixPath("binary.bin")),
        ChangedLines(
            PurePosixPath("edited.txt"),
            (range(2, 3), range(4, 5)),
            (range(2, 4), range(5, 6)),
        ),
        ChangedLines(PurePosixPath("removed.txt"), base=(range(1, 2),)),
        ChangedLines(PurePosixPath("with space.txt"), head=(range(1, 3),)),
    )


def test_a_file_that_becomes_a_symbolic_link_has_the_lines_of_both(tmp_path: Path):
    """
    Git prints such a file as one removed and one added, and lists its path once; the
    file listed after it keeps its own lines.
    """
    git = GitCommandRunner(tmp_path)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Test Author")
    git.run("config", "user.email", "author@example.com")
    base = git.commit_files(None, {"linked.py": "one\ntwo", "other.py": "one"}, "Files")
    edited = git.commit_files(base, {"other.py": "one\ntwo"}, "Edit")
    head = SymbolicLink(PurePosixPath("linked.py"), "other.py").commit_on(git, edited)
    assert CommitRange(git, base, head).changed_lines() == (
        ChangedLines(PurePosixPath("linked.py"), (range(1, 3),), (range(1, 2),)),
        ChangedLines(PurePosixPath("other.py"), head=(range(2, 3),)),
    )
