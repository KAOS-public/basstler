"""What one piece of each item costs, kept in memory."""


class Prices:
    def __init__(self, history):
        self._history = history
        self._prices = {}  # item -> cents for one piece

    def set(self, item, price):
        """Set what one piece of the item costs from now on."""
        self._history.write(self._prices, item, price)

    def of(self, item):
        """Return the price of the item, 0 if it has none."""
        return self._prices.get(item, 0)
