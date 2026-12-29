"""
Tests for :mod:`basstler.code_modification.file_actions` and
:mod:`basstler.code_modification.source_tree`: moving, creating and deleting files of a
source tree, and writing a tree to disk.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.code_modification.exceptions import (
    FileActionTargetError,
    FileExpectation,
)
from basstler.code_modification.file_actions import (
    FileCreation,
    FileDeletion,
    FileMove,
)
from basstler.code_modification.source_tree import SourceTree
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_tree import CommitTree

from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler_testing.constants.paths import RelocationTree
from basstler_testing.executable_stubs import NEEDS_EXECUTABLE_BIT

# %% the tree changed


@pytest.fixture
def before() -> SourceTree:
    """
    :return: The package whose tests import its helper and a sibling.
    """
    return SourceTree.from_directory(root=RelocationTree.BEFORE)


HELPER = Path("project/helper.py")
"""
The package's helper, in :func:`before`.
"""

SIBLING = Path("project/tests/sibling.py")
"""
The sibling of the package's tests, in :func:`before`.
"""


# %% moving a file


def test_a_moved_file_keeps_its_content_at_its_new_path(before):
    """
    The file is gone from where it was and holds the same bytes where it went.
    """
    moved = (
        FileMove(source=HELPER, destination=Path("helper.py"))
        .apply(target=before)
        .result
    )

    assert (HELPER in moved.files, moved.files[Path("helper.py")]) == (
        False,
        before.files[HELPER],
    )


def test_a_move_of_a_missing_file_is_refused(before):
    """
    A move names a file the tree must hold.
    """
    with pytest.raises(FileActionTargetError) as raised:
        FileMove(source=Path("missing.py"), destination=Path("helper.py")).apply(
            target=before
        )

    assert raised.value.expectation is FileExpectation.PRESENT


def test_a_move_onto_an_existing_file_is_refused(before):
    """
    A move never overwrites a file.
    """
    with pytest.raises(FileActionTargetError) as raised:
        FileMove(source=HELPER, destination=SIBLING).apply(target=before)

    assert raised.value.expectation is FileExpectation.ABSENT


# %% creating and deleting a file


def test_a_creation_is_undone_by_deleting_the_file(before):
    """
    Creating a file and applying the inverse gives back the tree created in.
    """
    applied = FileCreation(path=Path("new.py"), content=b"").apply(target=before)

    assert applied.inverse.apply(target=applied.result).result == before


def test_a_deletion_of_other_content_is_refused(before):
    """
    A deletion names the content it removes, so its inverse can create it again.
    """
    with pytest.raises(FileActionTargetError) as raised:
        FileDeletion(path=HELPER, content=b"other").apply(target=before)

    assert raised.value.expectation is FileExpectation.CONTENT


# %% writing a tree to disk


def test_a_tree_written_over_another_is_what_the_directory_holds(before, tmp_path):
    """
    Writing the relocated tree over the original leaves the directory holding exactly
    the relocated tree.
    """
    before.write(root=tmp_path, previous=SourceTree(files={}))
    moved = (
        FileMove(source=HELPER, destination=Path("helper.py"))
        .apply(target=before)
        .result
    )

    moved.write(root=tmp_path, previous=before)

    assert SourceTree.from_directory(root=tmp_path) == moved


def test_a_directory_a_write_empties_is_removed(before, tmp_path):
    """
    Writing the empty tree over one leaves no directory behind.
    """
    before.write(root=tmp_path, previous=SourceTree(files={}))

    SourceTree(files={}).write(root=tmp_path, previous=before)

    assert list(tmp_path.iterdir()) == []


@NEEDS_EXECUTABLE_BIT
def test_a_moved_executable_stays_executable_on_disk(tmp_path):
    """
    A file's executable bit travels with it, so a moved script still runs.
    """
    script = Path("run.sh")
    tree = SourceTree(files={script: b""}, executable=frozenset({script}))
    tree.write(root=tmp_path, previous=SourceTree(files={}))
    moved = (
        FileMove(source=script, destination=Path("bin") / script)
        .apply(target=tree)
        .result
    )

    moved.write(root=tmp_path, previous=tree)

    assert SourceTree.from_directory(root=tmp_path).executable == frozenset(
        {Path("bin") / script}
    )


def test_a_deleted_executable_is_created_executable_again(tmp_path):
    """
    Undoing a deletion restores the file's executable bit along with its content.
    """
    script = Path("run.sh")
    tree = SourceTree(files={script: b""}, executable=frozenset({script}))

    applied = FileDeletion(path=script, content=b"").apply(target=tree)

    assert applied.inverse.apply(target=applied.result).result == tree


# %% reading a tree from a commit


def test_a_tree_read_from_a_commit_is_the_tree_committed(before, tmp_path):
    """
    Every file comes back with its content, and an executable one as executable.
    """
    script = Path("run.sh")
    committed = before.change_files(added={script: b"echo run\n"}, executable=(script,))
    committed.write(root=tmp_path, previous=SourceTree(files={}))
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    git.run(GitSubcommand.ADD, GitOption.ALL_CHANGES)
    git.run(GitSubcommand.UPDATE_INDEX, GitOption.MAKE_EXECUTABLE, script.as_posix())
    git.run(
        GitOption.CONFIGURATION,
        f"{GitConfigurationKey.USER_NAME}=Test Author",
        GitOption.CONFIGURATION,
        f"{GitConfigurationKey.USER_EMAIL}=author@example.com",
        GitSubcommand.COMMIT,
        GitOption.QUIET,
        GitOption.MESSAGE,
        "Commit the tree",
    )

    tree = CommitTree(git=git, commit=git.commit_at(revision=UnresolvedRevision.head))
    assert SourceTree.from_commit(tree=tree) == committed
