"""How many pieces of an item should always be there, kept in memory."""


class Minimums:
    def __init__(self, history, stock, orders):
        self._history = history
        self._stock = stock
        self._orders = orders
        self._minimums = {}  # item -> pieces; 0 for no minimum

    def set(self, item, count):
        """Set the minimum of the item; a count of 0 removes it."""
        self._history.write(self._minimums, item, count)

    def low_items(self):
        """Return the set of items with fewer free pieces than their minimum.

        Free are the pieces in all places minus those in open orders, which
        may be fewer than 0. An item with a minimum of 0 is never low.
        """
        # A minimum of 0 is none, though its item may be short for orders.
        return {item for item in self.shortages() if self._minimums.get(item)}

    def shortages(self):
        """Return {item: pieces missing} for each item of which some are.

        Missing are the pieces in open orders plus the minimum, minus those
        in all places.
        """
        ordered = self._orders.open_pieces()
        missing = {
            item: (ordered[item] + self._minimums.get(item, 0)
                   - self._stock.total(item))
            for item in ordered.keys() | self._minimums.keys()}
        return {item: count for item, count in missing.items() if count > 0}
