"""
Reads that everything in one process asking for the same thing shares, such as a fetch
several session-start steps and setup checks need.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from threading import Lock
from typing import Any, ClassVar

from basstler.interruption import InterruptibleThreads


@dataclass(frozen=True, kw_only=True)
class SharedRead[Answer](ABC):
    """
    A read made once in a process, whose fields say what is read: equal reads have one
    answer.

    .. warning::
        The answer is kept until the process ends, so only a short process shares a read
        of something that changes.
    """

    answers: ClassVar[dict[SharedRead[Any], Future[Any]]] = {}
    """
    The answer of each read started in this process.
    """

    answers_lock: ClassVar[Lock] = Lock()
    """
    Held while a read is looked up or started, never while one runs.
    """

    @abstractmethod
    def read(self) -> Answer:
        """
        :return: What is read, now.
        """

    def answer(self) -> Answer:
        """
        :return: What the read found, the first time it was asked for in this process.
        :raises Exception: Whatever :meth:`read` raised, to everyone who asks.
        """
        with self.answers_lock:
            if self not in self.answers:
                executor = ThreadPoolExecutor(max_workers=1)
                self.answers[self] = executor.submit(self.read)
                executor.shutdown(wait=False)
            answer = self.answers[self]
        with InterruptibleThreads():
            return answer.result()
