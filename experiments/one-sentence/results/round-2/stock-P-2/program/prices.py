"""The prices of the items, in cents, and the discounts on large quantities."""


class Prices:
    def __init__(self, history):
        self._prices = {}
        # Whatever is kept must be written through this, so it can be undone.
        self._history = history

    def set(self, item, price):
        """Give the item a price, in place of the one it may have had."""
        self._history.write(self._prices, item, price)

    def of(self, item):
        """Return the price of the item, which is 0 if it has none."""
        return self._prices.get(item, 0)


class Discounts:
    def __init__(self, history):
        self._discounts = {}  # (lowest count, percent), by item
        # Whatever is kept must be written through this, so it can be undone.
        self._history = history

    def set(self, item, lowest_count, percent):
        """Give the item a discount, in place of the one it may have had.

        A percent of 0 is the same as no discount.
        """
        self._history.write(self._discounts, item, (lowest_count, percent))

    def percent_for(self, item, count):
        """Return how many percent off a line of this many pieces gets."""
        lowest_count, percent = self._discounts.get(item, (0, 0))
        return percent if count >= lowest_count else 0
