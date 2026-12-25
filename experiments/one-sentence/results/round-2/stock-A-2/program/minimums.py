"""How many pieces of an item should always be there, kept in memory."""
from name_numbers import NameNumbers


class Minimums(NameNumbers):
    def shortages(self, stock, ordered):
        """Return {item: pieces missing} for the items of which some are.

        Missing is what it takes to hand out what is `ordered`, a Counter of
        pieces by item, and still have the item's minimum in stock.
        """
        missing = {item: ordered[item] + self.get(item) - stock.total(item)
                   for item in ordered.keys() | self._values.keys()}
        return {item: pieces for item, pieces in missing.items() if pieces > 0}

    def low_items(self, stock, ordered):
        """Return the items of which less than their minimum is left to order.

        What is left is what the stock holds minus what is `ordered`, a
        Counter of pieces by item. It may be negative.
        """
        return self.shortages(stock, ordered).keys() & self._values.keys()
