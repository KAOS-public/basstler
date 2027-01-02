"""
Tests for reading the change between two commits.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange
from basstler.git.revision import UnresolvedRevision
from basstler.git_configuration import GitConfigurationKey
from basstler.git_option import GitOption
from basstler.git_subcommand import GitSubcommand
from basstler.old_and_new import OldAndNew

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

LATIN_1 = PurePosixPath("latin-1.txt")
"""
A file holding text in another encoding than UTF-8.
"""


@pytest.fixture
def commit_range(tmp_path: Path) -> CommitRange:
    """
    :return: A base commit and a head commit editing one file and adding another.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    git.run(GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, "Test Author")
    git.run(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_EMAIL,
        "author@example.com",
    )
    base = git.commit_files(
        parent=None,
        files={str(KEPT): "one\ntwo\nthree\n", str(UNTOUCHED): "same\n"},
        message="Base",
    )
    head = git.commit_files(
        parent=base,
        files={str(KEPT): "one\nTWO\nthree\n", str(ADDED): "new\n"},
        message="Head",
    )
    return CommitRange(
        git=git,
        end_commits=BaseAndHead(base=base, head=head),
    )


# %% edited lines


def test_edited_lines_are_the_removed_and_added_lines_without_hunk_headers(
    commit_range: CommitRange,
):
    """
    A file's edited lines are its removed and added lines, each behind its sign.
    """
    assert commit_range.edited_lines(path=KEPT) == ("-two", "+TWO")


def test_a_file_the_range_leaves_alone_has_no_edited_lines(
    commit_range: CommitRange,
):
    """
    A file both commits hold unchanged has no edited lines.
    """
    assert commit_range.edited_lines(path=UNTOUCHED) == ()


# %% file versions


def test_file_versions_read_only_the_paths_asked_for(commit_range: CommitRange):
    """
    Naming paths reads the versions of only those changed files.
    """
    assert [
        file.path for file in commit_range.file_versions(paths=frozenset({ADDED}))
    ] == [ADDED]


def test_a_file_that_is_not_utf_8_has_no_text_in_its_versions(
    commit_range: CommitRange,
):
    """
    Two texts that only differ in bytes no UTF-8 text holds must not pass for one; the
    files beside them are read as ever.
    """
    git = commit_range.git
    git.run(
        GitSubcommand.RESET,
        GitOption.QUIET,
        GitOption.HARD,
        commit_range.end_commits.head.object_hash,
    )
    file = git.working_directory / LATIN_1.name
    commits = []
    for text in ("café", "cafè"):
        file.write_bytes(f"{text}\n".encode("latin-1"))
        git.run(GitSubcommand.ADD, LATIN_1.name)
        git.run(GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, text)
        commits.append(git.commit_at(revision=UnresolvedRevision.head))
    before, after = commits

    added = CommitRange(
        git=git,
        end_commits=BaseAndHead(base=commit_range.end_commits.base, head=before),
    )
    edited = CommitRange(
        git=git,
        end_commits=BaseAndHead(base=before, head=after),
    )

    assert {
        file.path: (file.texts.base, file.texts.head)
        for file in (*added.file_versions(), *edited.file_versions())
    } == {
        KEPT: ("one\ntwo\nthree\n", "one\nTWO\nthree\n"),
        ADDED: (None, "new\n"),
        LATIN_1: (None, None),
    }
    removed, inserted = edited.edited_lines(path=LATIN_1)
    assert removed.removeprefix("-") != inserted.removeprefix("+")


def test_an_added_submodule_has_no_text_in_its_versions(commit_range: CommitRange):
    """
    A submodule's commit is another repository's, so there is no text of it to read.
    """
    git = commit_range.git
    submodule = PurePosixPath("submodule")
    head = commit_range.end_commits.head
    commit_elsewhere = "1" * len(head.object_hash)
    git.run(GitSubcommand.RESET, GitOption.QUIET, GitOption.HARD, head.object_hash)
    git.run(
        GitSubcommand.UPDATE_INDEX,
        GitOption.ADD_TO_INDEX,
        GitOption.CACHE_INFO,
        f"160000,{commit_elsewhere},{submodule}",
    )
    git.run(GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, "Add a submodule")
    added = CommitRange(
        git=git,
        end_commits=BaseAndHead(
            base=head, head=git.commit_at(revision=UnresolvedRevision.head)
        ),
    )

    assert {
        file.path: (file.texts.base, file.texts.head) for file in added.file_versions()
    } == {submodule: (None, None)}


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
        commit_range.trees.base.holds(path=path),
        commit_range.trees.head.holds(path=path),
    ) == (in_base, in_head)
