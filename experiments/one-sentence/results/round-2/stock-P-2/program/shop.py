"""All that the program keeps."""

from history import History
from kits import Recipes
from orders import Orders
from prices import Discounts, Prices
from stock import Stock


class Shop:
    def __init__(self):
        # One history for everything, so that undo takes back the latest change.
        self.history = History()
        self.stock = Stock(self.history)
        self.orders = Orders(self.history)
        self.prices = Prices(self.history)
        self.discounts = Discounts(self.history)
        self.recipes = Recipes(self.history)

    def low_items(self):
        """Return the set of items that are low, counting the open orders."""
        return self.stock.low_items(self.orders.open_pieces())

    def shortages(self):
        """Return (item, pieces to buy) for each item to buy, by name.

        With these, all open orders can be shipped and every minimum is kept.
        """
        return self.stock.shortages(self.orders.open_pieces())
