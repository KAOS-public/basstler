"""
A class named as one of the standard library, another defining the same method, and a
factory making the standard library's.
"""

from __future__ import annotations

import collections


class Counter:
    def update(self, iterable: str) -> None:
        print(iterable)


class Clock:
    def update(self, seconds: int) -> None:
        print(seconds)


def word_counter():
    return collections.Counter()
