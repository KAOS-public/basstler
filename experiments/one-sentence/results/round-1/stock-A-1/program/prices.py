"""The prices of the items, kept in memory."""

from collections import Counter


class Prices:
    def __init__(self, history):
        self._cents = Counter()  # item -> price of one piece, 0 meaning none
        self._history = history

    def set(self, item, price):
        """Set what one piece of the item costs from now on, in cents."""
        self._history.write(self._cents, item, price)

    def of(self, item):
        """Return what one piece of the item costs, 0 if it has no price."""
        return self._cents[item]
