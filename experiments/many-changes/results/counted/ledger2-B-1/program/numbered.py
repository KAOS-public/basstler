"""Things kept under numbers, such as holds and planned payments."""


class Numbered:
    """What has not ended, by number: 1, 2, 3, ... An ended one is forgotten."""

    def __init__(self):
        self._open = {}  # number -> item, in the order of the numbers
        self._last_number = 0  # never given out twice

    def add(self, item):
        """Keep the item and return its new number."""
        self._last_number += 1
        self._open[self._last_number] = item
        return self._last_number

    def has(self, number):
        # type(): true and 1.0 would otherwise find number 1.
        return type(number) is int and number in self._open

    def get(self, number):
        return self._open[number]

    def replace(self, number, item):
        """Keep another item under the number."""
        self._open[number] = item

    def end(self, number):
        del self._open[number]

    def highest_first(self):
        """Number and item of all that have not ended."""
        return list(reversed(self._open.items()))
