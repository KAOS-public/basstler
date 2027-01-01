"""
Calls that only wait for somebody else's answer, made side by side.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from basstler.interruption import InterruptibleThreads


@dataclass(frozen=True, kw_only=True)
class SimultaneousCalls:
    """
    Makes one call for each of many things, several at a time.
    """

    most_at_once: int = 8
    """
    How many calls wait for their answer at the same time.
    """

    def answers[Item, Answer](
        self, *, call: Callable[[Item], Answer], items: Iterable[Item]
    ) -> Iterator[Answer]:
        """
        .. warning::
            The calls run in threads, so they may share only what is read.

        :param call: What is called, from several threads at once.
        :param items: What it is called with, one call for each.
        :return: Each answer once it is there, in the order of the items.
        :raises Exception: Whatever the first call that failed raised; those not begun
            by then are not made.
        """
        with (
            ThreadPoolExecutor(max_workers=self.most_at_once) as executor,
            InterruptibleThreads(),
        ):
            yield from executor.map(call, items)
