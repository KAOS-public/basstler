"""
Tests for :mod:`basstler.git.remote_traffic`: the pipe a command's traffic is noted in,
the files it is noted in on Windows, and removing those left behind.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from datetime import timedelta
from pathlib import Path

import pytest

from basstler.git.locations import RemoteTrafficDirectory
from basstler.git.remote_traffic import FiledRemoteTraffic, PipedRemoteTraffic

from basstler_testing.waiting import wait_until

# %% traffic noted in a pipe

NEEDS_INHERITABLE_PIPE = pytest.mark.skipif(
    sys.platform == "win32", reason="Windows notes the traffic in a file"
)
"""
Skips a test of the pipe where a command cannot inherit one by its number.
"""

FIRST_NUMBER_NO_SCRIPT_USES = 100
"""
Below it, a script may close a descriptor and give its number to a file of its own.
"""


@NEEDS_INHERITABLE_PIPE
def test_only_the_watched_command_can_write_to_the_pipe() -> None:
    """
    Another program started meanwhile inherits no end of it, and a script git runs does
    not take its number for a file of its own.
    """
    with PipedRemoteTraffic.watched() as traffic:
        (descriptor,) = traffic.inherited_descriptors

        assert descriptor >= FIRST_NUMBER_NO_SCRIPT_USES
        assert not os.get_inheritable(descriptor)


@NEEDS_INHERITABLE_PIPE
def test_no_end_of_the_pipe_stays_open_after_the_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    The reading end is closed once nothing can write any more.
    """
    opened: list[int] = []
    pipe, close = os.pipe, os.close
    closed: list[int] = []

    def note_opened() -> tuple[int, int]:
        """
        Open a pipe and note its ends.
        """
        opened.extend(pipe())
        return opened[0], opened[1]

    def note_closed(descriptor: int) -> None:
        """
        Close a descriptor and note it.
        """
        close(descriptor)
        closed.append(descriptor)

    monkeypatch.setattr(os, "pipe", note_opened)
    monkeypatch.setattr(os, "close", note_closed)
    with PipedRemoteTraffic.watched():
        assert opened[1] in closed
        assert opened[0] not in closed

    wait_until(lambda: opened[0] in closed)


# %% traffic noted in a file


@pytest.fixture
def temporary_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    :return: The directory temporary files are made in, empty.
    """
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    return tmp_path


def test_a_file_written_to_ends_the_silence_and_is_emptied(
    temporary_directory: Path,
) -> None:
    """
    An untouched file is silence, however long ago the command started.
    """
    with FiledRemoteTraffic.watched() as traffic:
        time.sleep(0.2)
        limit = timedelta(seconds=0.1)
        silent_before = traffic.has_been_silent_for(limit=limit)
        traffic.trace.write_bytes(b"packet")
        silent_after = traffic.has_been_silent_for(limit=limit)
        size = traffic.trace.stat().st_size

    assert (silent_before, silent_after, size) == (True, False, 0)
    assert list(temporary_directory.iterdir()) == []


# %% files left behind


def test_a_file_left_behind_is_removed_once_it_is_old(
    temporary_directory: Path,
) -> None:
    """
    A young one may still be in use, and another program's directory is not ours.
    """
    old = temporary_directory / f"{RemoteTrafficDirectory.PREFIX}old"
    young = temporary_directory / f"{RemoteTrafficDirectory.PREFIX}young"
    foreign = temporary_directory / "old-but-of-another-program"
    for directory in (old, young, foreign):
        directory.mkdir()
        (directory / "trace").write_bytes(b"pack")
    two_days_ago = time.time() - timedelta(days=2).total_seconds()
    for directory in (old, foreign):
        os.utime(directory, (two_days_ago, two_days_ago))

    with FiledRemoteTraffic.watched():
        pass

    assert set(temporary_directory.iterdir()) == {young, foreign}


def test_a_file_a_command_still_has_open_is_left_as_it_is(
    temporary_directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Windows refuses to remove it, which must not stop the next command.
    """
    trace = temporary_directory / f"{RemoteTrafficDirectory.PREFIX}open" / "trace"
    trace.parent.mkdir()
    trace.write_bytes(b"pack")

    def refuse(path: str, **options: int) -> None:
        """
        :raises PermissionError: Always, as Windows does for a file that is open.
        """
        raise PermissionError(path)

    with monkeypatch.context() as patched:
        patched.setattr(os, "unlink", refuse)
        FiledRemoteTraffic.remove_abandoned(age=timedelta(0))

    assert trace.read_bytes() == b"pack"
