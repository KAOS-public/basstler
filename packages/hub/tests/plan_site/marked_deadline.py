"""
A deadline that passes once a file marks how far something has come.
"""

from __future__ import annotations

from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path

from basstler.playbook.session_start import Deadline

from basstler_testing.waiting import wait_until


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
