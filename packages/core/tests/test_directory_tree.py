"""
Tests for :mod:`basstler.directory_tree`: removing a directory and everything in it,
read-only entries included, as git leaves its object files on Windows.
"""

from __future__ import annotations

import errno
import os
import sys
from pathlib import Path
from stat import S_IMODE, S_IWUSR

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


def refuse_first_removal(monkeypatch: pytest.MonkeyPatch, *, name: str) -> None:
    """
    Refuse the first removal of an entry for its permissions, which root never meets.

    :param name: The entry's name.
    """
    unlink = os.unlink
    refused: list[str] = []

    def unlink_the_second_time(path: str, *, dir_fd: int | None = None) -> None:
        """
        :func:`os.unlink`, refused once for the entry.
        """
        if Path(path).name == name and not refused:
            refused.append(name)
            raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), path)
        unlink(path, dir_fd=dir_fd)

    monkeypatch.setattr(os, "unlink", unlink_the_second_time)


def mode_of(path: Path) -> int:
    """
    :param path: A file or directory.
    :return: Its permission bits.
    """
    return S_IMODE(path.stat().st_mode)


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows allows links only to some users"
)
def test_a_link_out_of_the_tree_is_removed_without_touching_what_it_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    An environment's interpreter is such a link, to a program other projects run.
    """
    interpreter = tmp_path / "python3"
    TextFile(path=interpreter).write(text="program")
    interpreter.chmod(FileMode.EXECUTABLE)
    tree = tmp_path / "environment"
    tree.mkdir()
    (tree / "python").symlink_to(interpreter)
    refuse_first_removal(monkeypatch, name="python")

    DirectoryTree(root=tree).remove()

    assert not tree.exists()
    assert mode_of(interpreter) == FileMode.EXECUTABLE


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Windows deletes a read-only file only once it is made writable",
)
@pytest.mark.parametrize("mode", [FileMode.EXECUTABLE, FileMode.READ_ONLY_FILE])
def test_a_file_that_has_another_name_outside_the_tree_keeps_its_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: FileMode
):
    """
    An installer may link an environment's files to those in its cache.
    """
    cached = tmp_path / "cached"
    TextFile(path=cached).write(text="module")
    cached.chmod(mode)
    tree = tmp_path / "environment"
    tree.mkdir()
    (tree / "module").hardlink_to(cached)
    refuse_first_removal(monkeypatch, name="module")

    DirectoryTree(root=tree).remove()

    assert not tree.exists()
    assert mode_of(cached) == mode


def test_the_directory_holding_the_tree_keeps_its_mode(tmp_path: Path):
    """
    A tree that cannot be removed for the directory it is in is refused, not forced.
    """
    holder = tmp_path / "holder"
    tree = holder / "tree"
    tree.mkdir(parents=True)
    holder.chmod(FileMode.READ_ONLY_DIRECTORY)
    mode_when_removed: list[int] = []

    DirectoryTree(root=tree).handle_refusal(
        removal=lambda path: mode_when_removed.append(mode_of(holder)),
        path=str(tree),
        refusal=PermissionError(),
    )

    assert mode_when_removed == [FileMode.READ_ONLY_DIRECTORY]


def test_a_directory_that_cannot_be_opened_is_removed_with_what_it_holds(
    tmp_path: Path,
):
    """
    It is refused while it is opened, before anything in it was removed.
    """
    closed = tmp_path / "closed"
    closed.mkdir()
    TextFile(path=closed / "file").write(text="text")
    closed.chmod(0)

    DirectoryTree(root=tmp_path).handle_refusal(
        removal=os.open, path=str(closed), refusal=PermissionError()
    )

    assert list(tmp_path.iterdir()) == []


def test_a_directory_still_refused_once_it_is_writable_raises_the_refusal(
    tmp_path: Path,
):
    """
    What refuses it is not its mode, so trying again would never end.
    """
    directory = tmp_path / "directory"
    directory.mkdir()
    refusal = PermissionError()

    with pytest.raises(PermissionError) as raised:
        DirectoryTree(root=tmp_path).handle_refusal(
            removal=os.open, path=str(directory), refusal=refusal
        )

    assert raised.value is refusal


def test_an_entry_already_gone_is_no_error(tmp_path: Path):
    """
    Something else may remove the same tree at the same time.
    """
    removals: list[str] = []

    DirectoryTree(root=tmp_path).handle_refusal(
        removal=removals.append, path="entry", refusal=FileNotFoundError()
    )

    assert removals == []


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
