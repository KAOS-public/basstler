"""The quantity discount of each item, kept in memory."""


class Discounts:
    def __init__(self, history):
        self._history = history
        self._discounts = {}  # item -> (from how many pieces, percent off)

    def set(self, item, least, percent):
        """Set the one discount of the item; 0 percent takes nothing off."""
        self._history.write(self._discounts, item, (least, percent))

    def percent_for(self, item, count):
        """Return the percent off a line of count pieces of the item."""
        least, percent = self._discounts.get(item, (0, 0))
        return percent if count >= least else 0
