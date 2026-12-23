"""
Tests for :mod:`basstler.git.remote_traffic`: the files a command's traffic is noted in
on Windows, and removing those left behind.
"""

from __future__ import annotations

import os
import tempfile
import time
from datetime import timedelta
from pathlib import Path

import pytest

from basstler.git.locations import RemoteTrafficDirectory
from basstler.git.remote_traffic import PACK_SIGNATURE, FiledRemoteTraffic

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


# %% the pack a command receives


def test_the_objects_of_a_pack_are_counted_in_notes_taken_in_parts(
    temporary_directory: Path,
) -> None:
    """
    A packet that only names a pack is none, and what follows the count changes nothing.
    """
    pack = PACK_SIGNATURE + (300).to_bytes(4)
    counts = []
    with FiledRemoteTraffic.watched() as traffic:
        for notes in (
            b"packet: fetch< PACK ...",
            pack[:6],
            pack[6:10],
            pack[10:],
            pack,
        ):
            traffic.take(notes)
            counts.append(traffic.received_object_count)

    assert counts == [0, 0, 0, 300, 300]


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
