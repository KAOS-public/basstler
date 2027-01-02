"""
Tests for basstler.file_lock: one holder at a time.
"""

from __future__ import annotations

from multiprocessing import get_context
from pathlib import Path

import pytest

from basstler.file_lock import FileLock
from basstler.text_file import TextFile


def count_up(directory: Path, times: int) -> None:
    """
    Add to the number a file holds, reading and writing it as two steps.

    :param directory: Where the file and its lock are.
    :param times: How often to add one.
    """
    counted = TextFile(path=directory / "count")
    for _ in range(times):
        with FileLock(path=directory / "count.lock").held():
            counted.write(text=str(int(counted.read()) + 1))


def test_what_several_processes_do_under_the_lock_is_not_mixed(tmp_path: Path):
    """
    Without the lock, two would read the same number and one addition would be lost.
    """
    counted = TextFile(path=tmp_path / "count")
    counted.write(text="0")
    processes = [
        get_context("spawn").Process(target=count_up, args=(tmp_path, 25))
        for _ in range(4)
    ]
    for process in processes:
        process.start()
    for process in processes:
        process.join()

    assert [process.exitcode for process in processes] == [0, 0, 0, 0]
    assert counted.read() == "100"


def test_the_lock_is_free_again_after_a_holder_failed(tmp_path: Path):
    """
    Its file stays, as another process may wait on it.
    """
    lock = FileLock(path=tmp_path / "lock")
    with pytest.raises(ZeroDivisionError), lock.held():
        raise ZeroDivisionError

    with lock.held():
        assert lock.path.read_bytes() == b""
