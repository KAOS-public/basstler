"""Things that are pending, each under its own number: 1, 2, 3, ..."""

from errors import Refused


class Numbered:
    unknown = ""  # the error for a number under which nothing is pending

    def __init__(self):
        self._open = {}  # number -> what has not ended, lowest number first
        self._last_number = 0

    def add(self, item):
        self._last_number += 1
        self._open[self._last_number] = item
        return self._last_number

    def find(self, number):
        """What is pending under a number."""
        # The type comes first: true and 1.0 would otherwise find number 1.
        if type(number) is not int or number not in self._open:
            raise Refused(self.unknown)
        return self._open[number]

    def end(self, number):
        del self._open[number]

    def change_all(self, change):
        """Puts `change(item)` in the place of each pending item."""
        for number, item in self._open.items():
            self._open[number] = change(item)

    def highest_first(self):
        """Pairs of number and item."""
        return reversed(self._open.items())
