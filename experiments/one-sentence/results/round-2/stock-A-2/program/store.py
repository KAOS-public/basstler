"""Everything that the program keeps."""
from discounts import Discounts
from history import History
from kits import Recipes
from limits import Limits
from minimums import Minimums
from name_numbers import NameNumbers
from orders import Orders
from stock import Stock


class Store:
    """The stock, orders, prices, discounts, minimums, limits and recipes.

    The changes of all of them go into one history.
    """

    def __init__(self):
        self.history = History()
        self.limits = Limits(self.history)  # pieces that fit into a place
        self.stock = Stock(self.history, self.limits)
        self.orders = Orders(self.history)
        self.prices = NameNumbers(self.history)  # cents for one piece
        self.discounts = Discounts(self.history)
        self.minimums = Minimums(self.history)
        self.recipes = Recipes(self.history)

    def low_items(self):
        """Return the items that are low."""
        return self.minimums.low_items(self.stock, self.orders.open_pieces())

    def shortages(self):
        """Return {item: pieces to buy} for the items that are short."""
        return self.minimums.shortages(self.stock, self.orders.open_pieces())
