"""
Tests for :mod:`basstler.code_modification.source_tree`: what writing a tree over the
one a directory was read as leaves alone.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.code_modification.exceptions import FileChangedSinceReadError
from basstler.code_modification.source_tree import SourceTree

from basstler_testing.executable_stubs import NEEDS_EXECUTABLE_BIT

# %% the tree read

CHANGED = Path("changed.txt")
"""
The file :func:`changed_tree` holds other content for.
"""

UNCHANGED = Path("unchanged.txt")
"""
The file :func:`changed_tree` holds as it was read.
"""


@pytest.fixture
def tree(tmp_path) -> SourceTree:
    """
    :return: The tree of two files ``tmp_path`` holds.
    """
    for path in (CHANGED, UNCHANGED):
        (tmp_path / path).write_bytes(b"read")
    return SourceTree.from_directory(root=tmp_path)


@pytest.fixture
def changed_tree(tree) -> SourceTree:
    """
    :return: :func:`tree` with other content for :data:`CHANGED`.
    """
    return tree.change_files(added={CHANGED: b"changed"})


# %% permissions


@NEEDS_EXECUTABLE_BIT
@pytest.mark.parametrize("mode", [0o700, 0o600, 0o710, 0o654])
def test_a_write_leaves_the_permissions_of_files_the_tree_held(mode, tmp_path, tree):
    """
    A file whose content is written, and one left as it is, may be used by the same
    people as before.
    """
    for path in tree.files:
        (tmp_path / path).chmod(mode)
    read = SourceTree.from_directory(root=tmp_path)

    read.change_files(added={CHANGED: b"changed"}).write(root=tmp_path, previous=read)

    modes = {
        path: (tmp_path / path).stat().st_mode & 0o777 for path in (CHANGED, UNCHANGED)
    }
    assert modes == {CHANGED: mode, UNCHANGED: mode}


# %% files edited since they were read


def test_an_edit_made_since_the_tree_was_read_is_kept(tmp_path, tree, changed_tree):
    """
    A file that no longer holds what was read is named and left as someone else saved
    it.
    """
    (tmp_path / CHANGED).write_bytes(b"saved by someone else")

    with pytest.raises(FileChangedSinceReadError) as raised:
        changed_tree.write(root=tmp_path, previous=tree)

    assert raised.value.path == CHANGED
    assert (tmp_path / CHANGED).read_bytes() == b"saved by someone else"


def test_a_file_edited_since_it_was_read_is_not_deleted(tmp_path, tree):
    """
    Removing a file would lose the edit as overwriting it does.
    """
    (tmp_path / CHANGED).write_bytes(b"saved by someone else")

    with pytest.raises(FileChangedSinceReadError):
        tree.change_files(added={}, removed=(CHANGED,)).write(
            root=tmp_path, previous=tree
        )

    assert (tmp_path / CHANGED).read_bytes() == b"saved by someone else"


def test_a_file_that_appeared_since_the_tree_was_read_is_not_overwritten(
    tmp_path, tree
):
    """
    A new file never takes the place of one the tree did not know.
    """
    added = Path("added.txt")
    (tmp_path / added).write_bytes(b"saved by someone else")

    with pytest.raises(FileChangedSinceReadError):
        tree.change_files(added={added: b"added"}).write(root=tmp_path, previous=tree)

    assert (tmp_path / added).read_bytes() == b"saved by someone else"


def test_an_edit_of_a_file_the_write_does_not_change_is_no_obstacle(
    tmp_path, tree, changed_tree
):
    """
    Only the files written have to be as they were read.
    """
    (tmp_path / UNCHANGED).write_bytes(b"saved by someone else")

    changed_tree.write(root=tmp_path, previous=tree)

    assert SourceTree.from_directory(root=tmp_path).files == {
        CHANGED: b"changed",
        UNCHANGED: b"saved by someone else",
    }
