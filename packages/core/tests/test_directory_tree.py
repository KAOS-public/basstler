"""
Tests for :mod:`basstler.directory_tree`: removing a directory and everything in it,
read-only entries included, as git leaves its object files on Windows.
"""

from __future__ import annotations

from pathlib import Path
from stat import S_IWUSR

import pytest

from basstler.directory_tree import DirectoryTree

from basstler_testing.constants.environment import FileMode
from basstler.text_file import TextFile

# %% removal


def test_a_tree_holding_read_only_entries_is_removed(tmp_path: Path):
    """
    A read-only directory stands in for git's read-only object files: neither can be
    deleted from as it is, on Linux and on Windows respectively.
    """
    tree = tmp_path / "clone"
    objects = tree / ".git" / "objects"
    objects.mkdir(parents=True)
    TextFile(path=objects / "object").write(text="blob")
    objects.chmod(FileMode.READ_ONLY_DIRECTORY)

    DirectoryTree(root=tree).remove()

    assert not tree.exists()


@pytest.mark.parametrize("ignore_non_permission_errors", [False, True])
def test_an_entry_refused_for_its_permissions_is_made_writable_and_removed_again(
    tmp_path: Path, ignore_non_permission_errors: bool
):
    """
    The refusal is handed over rather than provoked, because root is refused nothing.
    """
    objects = tmp_path / "objects"
    objects.mkdir()
    entry = objects / "object"
    TextFile(path=entry).write(text="blob")
    entry.chmod(FileMode.READ_ONLY_DIRECTORY)
    objects.chmod(FileMode.READ_ONLY_DIRECTORY)
    writable_when_removed: list[tuple[bool, bool]] = []

    def remove(path: str) -> None:
        """
        Record whether *path* and its directory are writable, then remove it.
        """
        writable_when_removed.append(
            (
                bool(objects.stat().st_mode & S_IWUSR),
                bool(entry.stat().st_mode & S_IWUSR),
            )
        )
        Path(path).unlink()

    DirectoryTree(
        root=tmp_path, ignore_non_permission_errors=ignore_non_permission_errors
    ).handle_refusal(removal=remove, path=entry.as_posix(), refusal=PermissionError())

    assert writable_when_removed == [(True, True)]
    assert list(objects.iterdir()) == []


def test_removing_a_tree_that_is_not_there_does_nothing(tmp_path: Path):
    """
    A missing tree is no error.
    """
    before = sorted(tmp_path.iterdir())

    DirectoryTree(root=tmp_path / "never-made").remove()

    assert sorted(tmp_path.iterdir()) == before


# %% ignoring errors


def test_a_refusal_that_is_no_permission_error_is_raised_by_default(tmp_path: Path):
    """
    Without :attr:`DirectoryTree.ignore_non_permission_errors`, a refusal making a tree
    writable does not cure is raised.
    """
    refusal = OSError("busy")
    removals: list[str] = []

    with pytest.raises(OSError) as raised:
        DirectoryTree(root=tmp_path).handle_refusal(
            removal=removals.append, path="entry", refusal=refusal
        )

    assert raised.value is refusal


def test_a_refusal_that_is_no_permission_error_is_ignored_when_errors_are(
    tmp_path: Path,
):
    """
    With :attr:`DirectoryTree.ignore_non_permission_errors`, the entry that refuses is
    left in place.
    """
    removals: list[str] = []

    DirectoryTree(root=tmp_path, ignore_non_permission_errors=True).handle_refusal(
        removal=removals.append, path="entry", refusal=OSError("busy")
    )

    assert removals == []


def test_a_tree_holding_read_only_entries_is_removed_when_errors_are_ignored(
    tmp_path: Path,
):
    """
    Ignoring errors still makes read-only entries writable, which is why the tree is
    removed rather than left.
    """
    tree = tmp_path / "clone"
    objects = tree / ".git" / "objects"
    objects.mkdir(parents=True)
    TextFile(path=objects / "object").write(text="blob")
    objects.chmod(FileMode.READ_ONLY_DIRECTORY)

    DirectoryTree(root=tree, ignore_non_permission_errors=True).remove()

    assert not tree.exists()


def test_an_entry_that_refuses_is_left_as_it_is_when_refused_entries_are_left(
    tmp_path: Path,
):
    """
    With :attr:`DirectoryTree.leave_refused_entries`, a permission error stands for a
    file a program has open, which making it writable would not cure.
    """
    entry = tmp_path / "open"
    TextFile(path=entry).write(text="pack")
    entry.chmod(FileMode.READ_ONLY_DIRECTORY)
    mode = entry.stat().st_mode
    removals: list[str] = []

    DirectoryTree(root=tmp_path, leave_refused_entries=True).handle_refusal(
        removal=removals.append, path=entry.as_posix(), refusal=PermissionError()
    )

    assert removals == []
    assert entry.stat().st_mode == mode
