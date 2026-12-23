"""
Ending the work of a command's threads when Ctrl-C interrupts it, which only the main
thread notices.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from dataclasses import dataclass
from datetime import timedelta
from types import TracebackType
from typing import ClassVar

from basstler.exit_codes import INTERRUPTED_EXIT_STATUS


@dataclass(frozen=True, kw_only=True)
class InterruptibleThreads:
    """
    A block of the main thread that waits for other threads: an interruption of it tells
    them to stop what they wait for.
    """

    time_to_end: timedelta | None = None
    """
    How long an interrupted process waits for its threads before it ends without them,
    ``None`` for until each has ended.
    """

    interrupted: ClassVar[threading.Event] = threading.Event()
    """
    Set once such a block was interrupted, for a thread that waits to look at.
    """

    def __enter__(self) -> None:
        """
        Begin the block.
        """

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """
        End the block, and with :attr:`time_to_end` the process, if it was interrupted.

        :param exception_type: The type of what the block raised.
        :param exception: What the block raised.
        :param traceback: Where it was raised.
        """
        if not isinstance(exception, KeyboardInterrupt):
            return
        self.interrupted.set()
        if self.time_to_end is None:
            return
        give_up = time.monotonic() + self.time_to_end.total_seconds()
        for thread in threading.enumerate():
            if thread is not threading.current_thread() and not thread.daemon:
                thread.join(timeout=max(0.0, give_up - time.monotonic()))
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(INTERRUPTED_EXIT_STATUS)
