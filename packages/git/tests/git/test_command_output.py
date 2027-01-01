"""
Tests for :mod:`basstler.git.command_output`.
"""

from __future__ import annotations

import os
import subprocess
import sys

from basstler.git.command_output import CommandOutputFile

import basstler_testing.counting_process
from basstler_testing.waiting import wait_until

# %% a process that goes on writing


def test_reading_leaves_what_is_written_meanwhile_where_it_belongs() -> None:
    """
    A process that shares the file's position with its reader loses no line, and
    overwrites none.
    """
    with CommandOutputFile.opened() as output:
        with subprocess.Popen(
            [sys.executable, basstler_testing.counting_process.__file__],
            stdin=subprocess.PIPE,
            stdout=output.file,
        ) as process:
            wait_until(lambda: output.text() != "")
            for _ in range(500):
                output.text()
            process.stdin.close()
        numbers = output.text().splitlines()

    assert numbers == [str(number) for number in range(len(numbers))]


# %% decoding


def test_line_ends_and_bytes_that_are_no_text_are_read_as_from_a_pipe() -> None:
    """
    Windows line ends are read as line ends, and no byte is lost.
    """
    with CommandOutputFile.opened() as output:
        os.write(output.file.fileno(), b"one\r\ntwo \xff\n")

        assert output.text() == "one\ntwo \udcff\n"
