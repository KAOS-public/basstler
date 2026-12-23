"""
Waiting for a file that marks how far something has come, and a deadline passing then.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path

from basstler.playbook.session_start import Deadline

PATIENCE_SECONDS = 120
"""
How long a test waits for what is certain to happen, so a slow computer fails none.
"""


def wait_until(condition: Callable[[], bool]) -> None:
    """
    :param condition: What to wait for, for at most :data:`PATIENCE_SECONDS`.
    """
    give_up = time.monotonic() + PATIENCE_SECONDS
    while not condition():
        assert time.monotonic() < give_up
        time.sleep(0.05)


@dataclass(frozen=True, kw_only=True)
class DeadlineOnceMarked(Deadline):
    """
    A deadline that passes when a file appears, however long that takes.
    """

    marker: Path
    """
    The file.
    """

    @property
    def has_passed(self) -> bool:
        """
        :attr:`Deadline.has_passed`, once :attr:`marker` exists.
        """
        return self.marker.exists()

    def wait_for(self, *answers: Future) -> None:
        """
        :meth:`Deadline.wait_for`, until :attr:`marker` exists.
        """
        wait_until(lambda: self.has_passed or all(answer.done() for answer in answers))
