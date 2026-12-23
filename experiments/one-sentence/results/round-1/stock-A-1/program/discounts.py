"""The quantity discounts of the items, kept in memory."""


class Discounts:
    def __init__(self, history):
        # item -> (lowest count that gets it, percent), 0 percent meaning none
        self._discounts = {}
        self._history = history

    def set(self, item, lowest, percent):
        """Set the one discount of the item, replacing any earlier one."""
        self._history.write(self._discounts, item, (lowest, percent))

    def percent_for(self, item, count):
        """Return the percent off a line of count pieces of the item."""
        lowest, percent = self._discounts.get(item, (0, 0))
        return percent if count >= lowest else 0
