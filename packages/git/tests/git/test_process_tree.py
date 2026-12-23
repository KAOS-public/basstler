"""
Tests for :mod:`basstler.git.process_tree`: a command and what it started are stopped.
"""

from __future__ import annotations

import signal
import subprocess
import sys

import pytest

from basstler.git.process_tree import StoppedProcessTree


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows kills a command without asking it first"
)
def test_a_command_that_does_not_end_when_asked_is_killed():
    """
    One that ignores the request, as does what it runs.
    """
    command = subprocess.Popen(
        ["sh", "-c", "trap '' TERM; echo ready; sleep 60; echo ended"],
        stdout=subprocess.PIPE,
        encoding="utf-8",
        start_new_session=True,
    )

    with command, StoppedProcessTree(process=command):
        assert command.stdout.readline() == "ready\n"

    assert command.returncode == -signal.SIGKILL


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows kills a command without asking it first"
)
def test_what_a_command_started_is_killed_though_the_command_ended():
    """
    The command ends when asked, but what it runs in the background ignores the request.
    """
    command = subprocess.Popen(
        ["sh", "-c", "(trap '' TERM; echo ready; sleep 60; echo ended) & wait"],
        stdout=subprocess.PIPE,
        encoding="utf-8",
        start_new_session=True,
    )

    with command:
        with StoppedProcessTree(process=command):
            assert command.stdout.readline() == "ready\n"
        # Ends only once no process holds the output any more.
        assert command.stdout.read() == ""

    assert command.returncode == -signal.SIGTERM
