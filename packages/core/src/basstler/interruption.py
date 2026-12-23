"""
Ending the work of a command's threads when Ctrl-C interrupts it, which only the main
thread notices.
"""

from __future__ import annotations

import os
import signal
import sys
import threading
import time
from dataclasses import dataclass
from datetime import timedelta
from types import FrameType, TracebackType
from typing import ClassVar, NoReturn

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
        Begin the block, which with :attr:`time_to_end` is interrupted at most once.
        """
        is_noticed = signal.getsignal(signal.SIGINT) is signal.default_int_handler
        if self.time_to_end is not None and is_noticed:
            signal.signal(signal.SIGINT, self.interrupt_once)

    @staticmethod
    def interrupt_once(signal_number: int, frame: FrameType | None) -> NoReturn:
        """
        Interrupt the main thread, and ignore every later Ctrl-C, which would interrupt
        what ends the process.

        :param signal_number: The signal received.
        :param frame: What the main thread ran.
        :raises KeyboardInterrupt: Always.
        """
        signal.signal(signal_number, signal.SIG_IGN)
        raise KeyboardInterrupt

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
            is_replaced = signal.getsignal(signal.SIGINT) is self.interrupt_once
            if self.time_to_end is not None and is_replaced:
                signal.signal(signal.SIGINT, signal.default_int_handler)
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
