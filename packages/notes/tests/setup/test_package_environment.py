"""
Tests for :mod:`basstler.setup.package_environment`: when a package environment is
abandoned, and removing it while no install can begin.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from basstler.directory_tree import DirectoryTree
from basstler.locations import BasstlerVariable
from basstler.setup.exceptions import InstallLockError
from basstler.setup.package_environment import PackageEnvironment
from basstler.text_file import TextFile

from basstler_testing.constants.environment import FileMode, SearchPathVariable
from basstler_testing.executable_stubs import ExecutableStubDirectory

ENDED_PROCESS_IDENTIFIER = 2**22 + 1
"""
A process id above the highest one Linux gives, so no process has it.
"""


def lock(environment: PackageEnvironment, process_identifier: int) -> None:
    """
    Hold an environment's install lock.

    :param environment: The environment.
    :param process_identifier: The process holding it.
    """
    environment.install_lock.directory.mkdir(parents=True)
    TextFile(path=environment.install_lock.holder_record).write(
        text=f"{process_identifier}\n"
    )


# %% when an environment is abandoned


def test_an_environment_is_abandoned_once_its_project_is_gone(
    environment: PackageEnvironment, project: Path
):
    """
    Its record is all that ties it to the project.
    """
    assert not environment.is_abandoned()

    project.rmdir()

    assert environment.is_abandoned()


@pytest.mark.parametrize(
    "record", [b"", b"gone", b"--path-format=absolute\n.git", b"\xff"]
)
def test_a_record_that_names_no_absolute_path_abandons_nothing(
    environment: PackageEnvironment, record: bytes
):
    """
    A git older than 2.31 echoes the option asking it for an absolute path, so such a
    record says nothing about whether the project is gone.
    """
    environment.project_record.write_bytes(record + b"\n")

    assert not environment.is_abandoned()


@pytest.mark.skipif(
    sys.platform != "linux", reason="only Linux allows any bytes in a file's name"
)
def test_a_project_whose_path_is_not_utf_8_is_found(
    environment: PackageEnvironment, tmp_path: Path
):
    """
    The record holds the bytes of the path.
    """
    project = os.fsencode(tmp_path) + b"/caf\xe9"
    os.mkdir(project)
    environment.project_record.write_bytes(project + b"\n")

    assert not environment.is_abandoned()

    os.rmdir(project)

    assert environment.is_abandoned()


def test_an_environment_that_names_no_project_is_not_abandoned(
    environment: PackageEnvironment,
):
    """
    One created before environments recorded their project may still be used.
    """
    environment.project_record.unlink()

    assert not environment.is_abandoned()


def test_an_environment_without_permission_is_not_abandoned(
    environment: PackageEnvironment, project: Path
):
    """
    Its record cannot be read, so it says nothing of its project.
    """
    environment.directory.chmod(0)

    is_abandoned = environment.is_abandoned()
    environment.directory.chmod(FileMode.EXECUTABLE)

    assert not is_abandoned


def test_a_project_below_a_directory_without_permission_is_not_gone(
    environment: PackageEnvironment, project: Path, tmp_path: Path
):
    """
    Whether it is still there cannot be seen.
    """
    closed = tmp_path / "closed"
    closed.mkdir()
    moved = project.rename(closed / project.name)
    TextFile(path=environment.project_record).write(text=f"{moved.as_posix()}\n")
    closed.chmod(0)

    is_abandoned = environment.is_abandoned()
    closed.chmod(FileMode.EXECUTABLE)

    assert not is_abandoned


def test_the_environment_the_session_runs_is_not_abandoned(
    environment: PackageEnvironment, project: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    A session exported an environment whose project has since gone; it still runs it.
    """
    monkeypatch.setenv(
        BasstlerVariable.ENVIRONMENT_DIRECTORY, str(environment.directory)
    )
    project.rmdir()

    assert not environment.is_abandoned()


def test_the_environment_of_this_interpreter_is_not_abandoned(
    environment: PackageEnvironment,
    project: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    Whatever the session names as its own, the one this code runs in is in use.
    """
    monkeypatch.setattr(sys, "prefix", str(environment.directory))
    monkeypatch.setenv(BasstlerVariable.ENVIRONMENT_DIRECTORY, str(tmp_path))
    project.rmdir()

    assert not environment.is_abandoned()


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows allows links only to some users"
)
def test_the_session_s_environment_is_recognised_by_another_path_to_it(
    environment: PackageEnvironment,
    project: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    The home directory may be reached through a link.
    """
    linked_home = tmp_path / "linked-home"
    linked_home.symlink_to(environment.home.directory)
    monkeypatch.setenv(
        BasstlerVariable.ENVIRONMENT_DIRECTORY,
        str(
            linked_home / environment.directory.relative_to(environment.home.directory)
        ),
    )
    project.rmdir()

    assert not environment.is_abandoned()


# %% removing one


def test_removes_an_abandoned_environment_and_gives_the_lock_back(
    environment: PackageEnvironment, project: Path
):
    """
    Nothing of it is left behind.
    """
    project.rmdir()

    assert environment.remove_if_abandoned()
    assert not environment.directory.exists()
    assert not environment.install_lock.directory.exists()


def test_keeps_an_environment_that_is_not_abandoned(environment: PackageEnvironment):
    """
    Its project may have come back since it was looked at.
    """
    assert not environment.remove_if_abandoned()
    assert environment.directory.is_dir()
    assert not environment.install_lock.directory.exists()


def test_keeps_the_environment_a_live_install_holds(
    environment: PackageEnvironment, project: Path, running_shell_process_id: int
):
    """
    The process is the one bash knows, whose ids are its own on Windows.
    """
    lock(environment, running_shell_process_id)
    project.rmdir()

    assert not environment.remove_if_abandoned()
    assert environment.directory.is_dir()
    assert environment.install_lock.holder_record.is_file()


def test_keeps_the_environment_an_install_takes_at_the_same_moment(
    environment: PackageEnvironment,
    project: Path,
    running_shell_process_id: int,
    stub_bin: ExecutableStubDirectory,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    The ``mkdir`` stub says it made the lock the install had just made.
    """
    stub_bin.install(executable_name="mkdir", stub_name="mkdir_of_ubuntu")
    monkeypatch.setenv(
        SearchPathVariable.EXECUTABLE_SEARCH_PATH, stub_bin.ahead_of_inherited_path()
    )
    lock(environment, running_shell_process_id)
    holder = TextFile(path=environment.install_lock.holder_record).read()
    project.rmdir()

    assert not environment.remove_if_abandoned()
    assert environment.directory.is_dir()
    assert TextFile(path=environment.install_lock.holder_record).read() == holder


def test_keeps_the_environment_a_lock_without_a_process_number_holds(
    environment: PackageEnvironment, project: Path
):
    """
    An install that has just taken the lock has not recorded its process yet.
    """
    environment.install_lock.directory.mkdir(parents=True)
    project.rmdir()

    assert not environment.remove_if_abandoned()
    assert environment.directory.is_dir()
    assert environment.install_lock.directory.is_dir()


def test_removes_the_environment_an_ended_install_left_locked(
    environment: PackageEnvironment, project: Path
):
    """
    The lock goes with the environment.
    """
    lock(environment, ENDED_PROCESS_IDENTIFIER)
    project.rmdir()

    assert environment.remove_if_abandoned()
    assert not environment.directory.exists()
    assert not environment.install_lock.directory.exists()


def test_no_install_can_begin_while_an_environment_is_removed(
    environment: PackageEnvironment, project: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    A second attempt to take the lock is refused until the environment is gone.
    """
    project.rmdir()
    remove = DirectoryTree.remove
    taken_meanwhile: list[bool] = []

    def try_the_lock_and_remove(tree: DirectoryTree) -> None:
        """
        :param tree: The tree to remove.
        """
        with environment.install_lock.attempt() as is_taken:
            taken_meanwhile.append(is_taken)
        remove(tree)

    monkeypatch.setattr(DirectoryTree, "remove", try_the_lock_and_remove)

    assert environment.remove_if_abandoned()
    assert taken_meanwhile == [False]


def test_the_lock_names_its_holder_where_bash_overwrites_no_file(
    environment: PackageEnvironment, monkeypatch: pytest.MonkeyPatch
):
    """
    An exported ``SHELLOPTS`` sets ``noclobber`` in every bash started.
    """
    monkeypatch.setenv("SHELLOPTS", "noclobber")
    assert not environment.install_lock.directory.exists()

    with environment.install_lock.attempt() as is_taken:
        holder = TextFile(path=environment.install_lock.holder_record).read()

    assert is_taken
    assert holder.strip().isdigit()


def test_a_lock_that_cannot_be_taken_is_raised(
    environment: PackageEnvironment, project: Path
):
    """
    A file in the lock's place stands in for a directory that cannot be written to.
    """
    project.rmdir()
    lock_directory = environment.install_lock.directory
    lock_directory.parent.mkdir()
    TextFile(path=lock_directory).write(text="")

    with pytest.raises(InstallLockError) as raised:
        environment.remove_if_abandoned()

    assert raised.value.directory == lock_directory
    assert environment.directory.is_dir()


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows allows links only to some users"
)
def test_only_the_link_is_removed_where_an_environment_is_one(
    environment: PackageEnvironment, project: Path, tmp_path: Path
):
    """
    What it names was never one of basstler's environments.
    """
    outside = tmp_path / "outside"
    environment.directory.rename(outside)
    environment.directory.symlink_to(outside)
    project.rmdir()

    assert environment.remove_if_abandoned()
    assert not environment.directory.is_symlink()
    assert outside.is_dir()
