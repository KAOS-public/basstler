"""Things that wait under a number until they end."""

from errors import Refused


class Numbered:
    """Entries numbered 1, 2, 3, ... ; a number is never given out twice.

    A subclass names in `unknown` the error for a number with no entry.
    """

    unknown: str

    def __init__(self):
        self._running = {}
        self._last_number = 0

    def add(self, entry):
        """Keep the entry and return its number."""
        self._last_number += 1
        self._running[self._last_number] = entry
        return self._last_number

    def find(self, number):
        """The entry with this number; `number` may be any JSON value."""
        # type() first: True and 1.0 would otherwise find number 1.
        if type(number) is not int or number not in self._running:
            raise Refused(self.unknown)
        return self._running[number]

    def change_each(self, change):
        """Put `change(entry)` in the place of every entry; numbers stay."""
        for number, entry in self._running.items():
            self._running[number] = change(entry)

    def end(self, number):
        del self._running[number]

    def newest_first(self):
        """Pairs of number and entry, highest number first."""
        return reversed(self._running.items())
