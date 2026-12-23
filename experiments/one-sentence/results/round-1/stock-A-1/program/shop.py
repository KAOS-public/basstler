"""Everything the program keeps, in memory."""

from discounts import Discounts
from history import History
from kits import Kits
from orders import Orders
from prices import Prices
from stock import Stock


class Shop:
    def __init__(self):
        self.history = History()  # every write to kept data is reported here
        self.stock = Stock(self.history)
        self.orders = Orders(self.history)
        self.prices = Prices(self.history)
        self.discounts = Discounts(self.history)
        self.kits = Kits(self.history)

    def low_items(self):
        """Return the items that are low, counting ordered pieces as gone."""
        return self.stock.low_items(self.orders.open_pieces())
