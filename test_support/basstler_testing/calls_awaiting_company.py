"""
Calls that are only answered together, which shows that they are made side by side.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from threading import Barrier


@dataclass(kw_only=True)
class CallsAwaitingCompany:
    """
    Where each of several calls waits until the others are made too.
    """

    expected_count: int
    """
    How many have to wait at the same time.
    """

    longest_wait: timedelta = timedelta(seconds=20)
    """
    How long a call waits before it fails for want of the others.
    """

    barrier: Barrier = field(init=False)
    """
    What they wait at.
    """

    def __post_init__(self) -> None:
        """
        Expect the calls.
        """
        self.barrier = Barrier(self.expected_count)

    def wait(self) -> None:
        """
        :raises threading.BrokenBarrierError: If the others do not come in time.
        """
        self.barrier.wait(timeout=self.longest_wait.total_seconds())
