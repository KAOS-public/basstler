"""Everything the program keeps."""

from discounts import Discounts
from history import History
from kits import Kits
from limits import Limits
from minimums import Minimums
from orders import Orders
from prices import Prices
from stock import Stock


class Shop:
    def __init__(self):
        # One journal for all parts, so that undo takes back changes in turn.
        self.history = History()
        self.limits = Limits(self.history)
        self.stock = Stock(self.history, self.limits)
        self.prices = Prices(self.history)
        self.discounts = Discounts(self.history)
        self.orders = Orders(self.history, self.prices, self.discounts)
        self.minimums = Minimums(self.history, self.stock, self.orders)
        self.kits = Kits(self.history)
