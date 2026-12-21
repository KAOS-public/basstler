"""
Tests for running git in a checkout.
"""

from __future__ import annotations

from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation

# %% non-ASCII file contents


def test_file_round_trips_non_ascii_text(tmp_path: Path) -> None:
    """
    Text committed as a file reads back unchanged, characters beyond ASCII included.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Test Author")
    git.run("config", "user.email", "author@example.com")
    text = TextFile(path=DatasetLocation.NON_ASCII_TEXT).read().rstrip("\n")

    commit = git.commit_files(
        parent=None, files={"notes.txt": text}, message="Add notes"
    )

    assert git.file_at(commit=commit, path="notes.txt") == text


# %% merging two commits


def test_a_merge_commit_names_the_two_commits_it_merges(tmp_path: Path) -> None:
    """
    The merge commit records both merged commits, in order, as its parents.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run("init", "--quiet")
    git.run("config", "user.name", "Test Author")
    git.run("config", "user.email", "author@example.com")
    start = git.commit_files(parent=None, files={"start.txt": "start"}, message="Start")
    first = GitCommit(
        object_hash=git.commit_files(
            parent=start, files={"first.txt": "first"}, message="First"
        )
    )
    second = GitCommit(
        object_hash=git.commit_files(
            parent=start, files={"second.txt": "second"}, message="Second"
        )
    )

    merge = git.merge_commit(first=first, second=second, message="Merge")

    assert (merge.first_parent, merge.second_parent) == (first, second)
    assert git.run("rev-list", "--parents", "--max-count=1", merge.object_hash) == (
        f"{merge.object_hash} {first.object_hash} {second.object_hash}"
    )
