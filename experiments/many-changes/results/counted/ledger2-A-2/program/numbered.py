"""Things that are numbered when they are added and stay until they are ended."""

import itertools

from checks import Refused


class Numbered:
    # The error code for a number that stands for nothing.
    unknown: str

    def __init__(self):
        # Only what has not ended, by number, oldest first.
        self._running = {}
        self._numbers = itertools.count(1)

    def add(self, item):
        """Keep the item and return its new number."""
        number = next(self._numbers)
        self._running[number] = item
        return number

    def find(self, number):
        """Return the item with this number, unless there is none or it ended."""
        # type() first: true and 1.0 would find number 1, a list cannot be a key.
        if type(number) is not int or number not in self._running:
            raise Refused(self.unknown)
        return self._running[number]

    def change_each(self, changed):
        """Put changed(item) in the place of every item, under its number."""
        for number, item in self._running.items():
            self._running[number] = changed(item)

    def end(self, number):
        del self._running[number]

    def newest_first(self):
        """Return number and item of everything that has not ended."""
        return list(reversed(self._running.items()))
