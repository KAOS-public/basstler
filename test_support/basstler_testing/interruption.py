"""
Interrupting a command as Ctrl-C in its terminal does.
"""

from __future__ import annotations

import os
import signal
import subprocess
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from basstler_testing.waiting import PATIENCE_SECONDS, wait_until


@dataclass(frozen=True, kw_only=True)
class InterruptedCommand:
    """
    A command that was interrupted, with what it printed until every process it started
    had ended.
    """

    exit_status: int
    """
    The status it ended with, as :class:`subprocess.Popen` gives it.
    """

    output: str
    """
    What it wrote to its standard output.
    """

    @classmethod
    def run(
        cls,
        command: Sequence[str],
        *,
        directory: Path,
        environment: dict[str, str],
        is_underway: Callable[[], bool],
        interruptions: int = 1,
    ) -> InterruptedCommand:
        """
        Start a command, interrupt its process group, and wait for all it started.

        :param command: The command and its arguments.
        :param directory: Where it runs.
        :param environment: Every variable set for it.
        :param is_underway: Whether it does what it is to be interrupted in.
        :param interruptions: How often it is interrupted, within one second.
        :return: How it ended.
        """
        ended, held_while_running = os.pipe()
        process = subprocess.Popen(
            command,
            cwd=directory,
            env=environment,
            # Everything the command starts inherits this, and nothing writes to it.
            stdin=held_while_running,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            encoding="utf-8",
            start_new_session=True,
        )
        os.close(held_while_running)
        wait_until(is_underway)
        for _ in range(interruptions):
            os.killpg(process.pid, signal.SIGINT)
            time.sleep(0.5 / interruptions)
        output, _ = process.communicate(timeout=PATIENCE_SECONDS)
        os.read(ended, 1)
        os.close(ended)
        return cls(exit_status=process.returncode, output=output)
